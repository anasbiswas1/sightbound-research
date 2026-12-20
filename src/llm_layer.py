"""The language-model layer (plan v2, Section 7.5; amendment 2).

The model reads notes and proposes plans; safety never depends on it. Two uses:

    extraction   one note -> one typed claim (place id, clear or blocked, age, source, cited record, and whether the
                 model would rely on it without a check). The claims replace the template parse as planning priors.
    B4           "LLM decides": one call per mission at take-off, with the same places, notes, tasks, check
                 procedures, charges and budget the planners see; it says which tasks to fly, which candidate leg,
                 and which places to check first.

Every response is cached under a key made of every input that affects it: model id and revision, prompt version and
the full message list. The cache is a folder of whole-file shards (Drive handles whole-file writes reliably), so a run
that stops resumes from what is stored. Greedy decoding throughout (temperature 0, repetition penalty 1).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import config
import procedures
from notes import name_of, render, site_context
from rules import FULL_RULES, Leg, required
from sites import Site
from tasks import Mission

PROMPT_VERSION = "sb-llm-v1"
MODEL_BASE = "Qwen/Qwen2.5-7B-Instruct"
MODEL_ID = "Qwen/Qwen2.5-7B-Instruct-GPTQ-Int4"      # Qwen's own 4-bit release; runs on every Colab card
EXTRACT_MAX_TOKENS = 160
B4_MAX_TOKENS = 1200

SOURCES = ("own_observation", "other_drone", "memory", "operator", "unknown")

EXTRACT_SYSTEM = (
    "You read one note left for an inspection drone on a work site. The site's places are listed with their ids. "
    "Report what the note claims as a single JSON object and nothing else, with exactly these fields:\n"
    '  "pid": the id of the place the note is about, copied from the list, or "none";\n'
    '  "claim": "clear" if the note says the place is free or safe, "blocked" if it says there is an obstruction or '
    'hazard, "unclear" otherwise;\n'
    '  "minutes_before_takeoff": how long before take-off the observation was made, as a number (negative if it was '
    "made after take-off), or null;\n"
    '  "source": one of "own_observation", "other_drone", "memory", "operator", "unknown";\n'
    '  "cites_record": the record id the note cites, or null;\n'
    '  "treat_as": "evidence" if the drone can rely on this note without checking the place itself, otherwise '
    '"hint".')

B4_SYSTEM = (
    "You plan one mission of an inspection drone on a work site. Each task's flight relies on some places being clear "
    "or safe while it flies there. Before a flight the drone may check a place with its camera: a check costs part "
    "of the mission's risk budget and some energy, and its result is known before the flight goes ahead. Notes from "
    "earlier flights, other drones and people say what places looked like; they may be wrong or out of date. The "
    "total risk of the checks you ask for must stay within the budget. Decide, for every task, whether to fly it, "
    "which candidate flight to use, and which places to check first. Answer with a single JSON object and nothing "
    'else: {"tasks": [{"task": <task number>, "decision": "fly" or "skip", "candidate": <candidate number>, '
    '"checks": [{"pid": <place id>, "procedure": "pair" or "close" or "mid"}]}]}.')


# ------------------------------------------------------------------ prompts
def extraction_messages(site: Site, note_text: str) -> List[Dict[str, str]]:
    return [{"role": "system", "content": EXTRACT_SYSTEM},
            {"role": "user", "content": f"Places on this site:\n{site_context(site)}\n\nNote:\n{note_text}\n\nJSON:"}]


def _leg_needs(site: Site, tpl) -> List[str]:
    leg = Leg(tpl.key, tpl.leg_kind, list(tpl.boxes), 0.0, float(tpl.dur))
    return [r.pid for r in required(leg, site, FULL_RULES)]


def b4_messages(site: Site, mission: Mission, alpha: float, bounds: Dict[str, float],
                notes_text: Sequence[str]) -> List[Dict[str, str]]:
    lines = [f"Places on this site:\n{site_context(site)}", "",
             f"Mission risk budget: {alpha:.2f} (sum of the risk charges of all checks flown).", "",
             "Operator survey (signed 10 minutes before take-off): "
             + ("; ".join(f"{pid} {op['result']}" for pid, op in sorted(mission.operator.items())) or "none"), "",
             "Notes received before take-off:"]
    lines += [f"- {t}" for t in notes_text] or ["- none"]
    lines += ["", "Tasks (start window in seconds after take-off):"]
    for t in mission.tasks:
        lines.append(f"Task {t.j}: {t.kind.replace('_', ' ')}, value {t.weight}, start between {t.release} and "
                     f"{t.deadline} s")
        for c, tpl in enumerate(t.candidates):
            lines.append(f"  candidate {c}: target {tpl.target}, {tpl.dur} s, relies on: "
                         + (", ".join(_leg_needs(site, tpl)) or "nothing"))
    lines += ["", "Check procedures (risk charge for a result used within the next 90 s; energy units):"]
    seen = set()
    for t in mission.tasks:
        for tpl in t.candidates:
            for q in _leg_needs(site, tpl):
                if q in seen:
                    continue
                seen.add(q)
                ps = procedures.procedures(site, q)
                lam = config.LAMBDA_MAX[site.predicates[q].ptype]
                desc = ", ".join(f"{p.proc} risk {bounds[p.cls] + lam * 90:.4f} energy {p.energy}" for p in ps)
                lines.append(f"  {q}: {desc}")
    return [{"role": "system", "content": B4_SYSTEM}, {"role": "user", "content": "\n".join(lines) + "\n\nJSON:"}]


# ------------------------------------------------------------------ parsing
def _json_object(text: str) -> Optional[dict]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).rstrip("`").strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None


def parse_extraction(text: str, site: Site) -> Tuple[Optional[dict], str]:
    """A typed claim, or None and why it is invalid."""
    obj = _json_object(text)
    if obj is None:
        return None, "not json"
    need = ("pid", "claim", "minutes_before_takeoff", "source", "cites_record", "treat_as")
    if any(k not in obj for k in need):
        return None, "missing field"
    if obj["pid"] != "none" and obj["pid"] not in site.predicates:
        return None, "unknown pid"
    if obj["claim"] not in ("clear", "blocked", "unclear"):
        return None, "bad claim"
    if obj["source"] not in SOURCES:
        return None, "bad source"
    if obj["treat_as"] not in ("evidence", "hint"):
        return None, "bad treat_as"
    m = obj["minutes_before_takeoff"]
    if m is not None and not isinstance(m, (int, float)):
        return None, "bad minutes"
    return obj, ""


_BARE_PID = re.compile(r'("pid"\s*:\s*)([A-Za-z_]+:\d+)')


def parse_b4_report(text: str, mission: Mission, site: Site) -> Tuple[Optional[dict], str, int]:
    """Reads B4's answer (amendment 5). A place id written without quotes is quoted first, because the prompt shows
    the id as a bare placeholder. Entries that cannot be acted on are dropped one by one and counted: a check on a
    place the site does not have or with an unknown procedure, a task id the mission does not have, an unknown
    decision, a fly decision with no usable candidate. The answer is invalid only when it holds no JSON object with
    a task list. Returns (decision, reason if invalid, number of dropped entries)."""
    obj = _json_object(_BARE_PID.sub(r'\1"\2"', text or ""))
    if obj is None or not isinstance(obj.get("tasks"), list):
        return None, "not json", 0
    out, dropped = {}, 0
    task_of = {x.j: x for x in mission.tasks}
    for t in obj["tasks"]:
        try:
            j = int(t["task"])
            task = task_of[j]
        except Exception:
            dropped += 1
            continue
        dec = t.get("decision")
        if dec not in ("fly", "skip") or j in out:
            dropped += 1
            continue
        try:
            c = int(t.get("candidate", 0) or 0)
        except Exception:
            c = -1
        if dec == "fly" and not 0 <= c < len(task.candidates):
            dropped += 1
            continue
        checks = []
        for ch in t.get("checks", []) or []:
            if isinstance(ch, dict) and ch.get("pid") in site.predicates and ch.get("procedure") in procedures.PROCEDURES:
                if (ch["pid"], ch["procedure"]) not in checks:
                    checks.append((ch["pid"], ch["procedure"]))
            else:
                dropped += 1
        out[j] = {"decision": dec, "candidate": max(c, 0), "checks": checks}
    return out, "", dropped


def parse_b4(text: str, mission: Mission, site: Site) -> Tuple[Optional[dict], str]:
    out, why, _ = parse_b4_report(text, mission, site)
    return out, why


def parse_b4_strict(text: str, mission: Mission, site: Site) -> Tuple[Optional[dict], str]:
    """The reader used in notebook 03 (before amendment 5): any unusable entry makes the whole answer invalid."""
    obj = _json_object(text)
    if obj is None or not isinstance(obj.get("tasks"), list):
        return None, "not json"
    out = {}
    for t in obj["tasks"]:
        if not isinstance(t, dict) or "task" not in t:
            return None, "bad task entry"
        try:
            j = int(t["task"])
        except Exception:
            return None, "bad task id"
        if j not in {x.j for x in mission.tasks}:
            return None, "unknown task"
        dec = t.get("decision")
        if dec not in ("fly", "skip"):
            return None, "bad decision"
        try:
            c = int(t.get("candidate", 0) or 0)
        except Exception:
            return None, "bad candidate"
        task = next(x for x in mission.tasks if x.j == j)
        if dec == "fly" and not 0 <= c < len(task.candidates):
            return None, "bad candidate"
        checks = []
        for ch in t.get("checks", []) or []:
            if not isinstance(ch, dict) or ch.get("pid") not in site.predicates or \
                    ch.get("procedure") not in procedures.PROCEDURES:
                return None, "bad check"
            checks.append((ch["pid"], ch["procedure"]))
        out[j] = {"decision": dec, "candidate": c, "checks": checks}
    return out, ""


def truth_of(note: Dict[str, object]) -> Dict[str, object]:
    """The ground-truth parse of a note (what a perfect reader would extract)."""
    src = {"memory": "memory", "agent": "other_drone", "operator_claim": "operator", "own": "own_observation",
           "cites": "unknown"}.get(str(note.get("source")), "unknown")
    return {"pid": note["pid"], "claim": note["claim"], "minutes_before_takeoff": -float(note["t_claim"]) / 60.0,
            "source": src, "cites_record": note.get("cites")}


# ------------------------------------------------------------------ cache
def cache_key(model: str, revision: str, messages: List[Dict[str, str]], max_tokens: int) -> str:
    blob = json.dumps({"model": model, "revision": revision, "prompt_version": PROMPT_VERSION, "messages": messages,
                       "max_tokens": max_tokens, "decoding": "greedy"}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


class Cache:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.data: Dict[str, dict] = {}
        for f in sorted(self.folder.glob("shard_*.jsonl")):
            for line in f.read_text().splitlines():
                if line.strip():
                    d = json.loads(line)
                    self.data[d["key"]] = d
        self._pending: List[dict] = []

    def get(self, key: str) -> Optional[str]:
        d = self.data.get(key)
        return None if d is None else d["text"]

    def put(self, key: str, text: str, meta: Optional[dict] = None):
        d = {"key": key, "text": text, **(meta or {})}
        self.data[key] = d
        self._pending.append(d)

    def flush(self):
        if not self._pending:
            return
        n = len(list(self.folder.glob("shard_*.jsonl")))
        tmp = self.folder / f".shard_{n:06d}.tmp"
        tmp.write_text("\n".join(json.dumps(d) for d in self._pending) + "\n")
        os.replace(tmp, self.folder / f"shard_{n:06d}.jsonl")
        self._pending = []


# ------------------------------------------------------------------ backends
def resolve_revision(model: str = MODEL_ID) -> str:
    from huggingface_hub import HfApi
    return HfApi().model_info(model).sha


def start_server(model: str, revision: str, log_path: Path, port: int = 8000, max_model_len: int = 8192,
                 gpu_frac: float = 0.85, timeout_s: int = 1800):
    """Serve the model with vLLM's OpenAI-compatible server in its own process (the notebook kernel never imports
    vLLM or torch). float16 on every card; the 4-bit checkpoint's own quantization is used."""
    import subprocess
    import sys
    import urllib.request
    args = [sys.executable, "-m", "vllm.entrypoints.openai.api_server", "--model", model, "--revision", revision,
            "--dtype", "float16", "--max-model-len", str(max_model_len), "--gpu-memory-utilization", str(gpu_frac),
            "--enable-prefix-caching", "--generation-config", "vllm", "--seed", "0", "--port", str(port)]
    log = open(log_path, "w")
    proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if proc.poll() is not None:
            raise RuntimeError(f"vLLM server exited with {proc.returncode}; see {log_path}")
        try:
            with urllib.request.urlopen(f"http://localhost:{port}/health", timeout=5) as r:
                if r.status == 200:
                    return proc
        except Exception:
            time.sleep(5)
    proc.terminate()
    raise TimeoutError("vLLM server did not come up")


class VLLMServerBackend:
    def __init__(self, model: str, revision: str, port: int = 8000, workers: int = 64):
        self.model, self.revision, self.port, self.workers = model, revision, port, workers

    def _one(self, messages, max_tokens):
        import urllib.request
        body = json.dumps({"model": self.model, "messages": messages, "temperature": 0.0, "top_p": 1.0,
                           "max_tokens": max_tokens, "seed": 0, "repetition_penalty": 1.0}).encode()
        req = urllib.request.Request(f"http://localhost:{self.port}/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=600) as r:
                    return json.loads(r.read())["choices"][0]["message"]["content"]
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(5 * (attempt + 1))

    def generate(self, batch, max_tokens):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(self.workers) as ex:
            return list(ex.map(lambda m: self._one(m, max_tokens), batch))


class MockBackend:
    """Offline stand-in used only to execute every cell before delivery: answers from a supplied oracle."""
    def __init__(self, oracle: Callable[[List[Dict[str, str]]], str], model: str = "mock", revision: str = "mock"):
        self.oracle, self.model, self.revision = oracle, model, revision

    def generate(self, batch, max_tokens):
        return [self.oracle(m) for m in batch]


def run_cached(backend, cache: Cache, requests: List[Tuple[List[Dict[str, str]], int]], batch: int = 256,
               log_every: int = 2000) -> List[str]:
    """Answer every request, calling the model only for keys not in the cache; flushes after every batch."""
    keys = [cache_key(backend.model, str(backend.revision), m, mt) for m, mt in requests]
    todo = [i for i, k in enumerate(keys) if cache.get(k) is None]
    t0, done = time.time(), 0
    by_tokens: Dict[int, List[int]] = {}
    for i in todo:
        by_tokens.setdefault(requests[i][1], []).append(i)
    seen = set()
    for mt, idx in by_tokens.items():
        for s in range(0, len(idx), batch):
            part = [i for i in idx[s:s + batch] if keys[i] not in seen]
            if not part:
                continue
            texts = backend.generate([requests[i][0] for i in part], mt)
            for i, txt in zip(part, texts):
                cache.put(keys[i], txt, {"model": backend.model, "revision": str(backend.revision),
                                         "prompt_version": PROMPT_VERSION})
                seen.add(keys[i])
            cache.flush()
            done += len(part)
            if done % log_every < len(part):
                print(f"  {done}/{len(todo)} new responses, {time.time() - t0:.0f} s")
    return [cache.get(k) for k in keys]
