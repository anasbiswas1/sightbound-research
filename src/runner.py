"""Batch runner for the test study (docs/preregistration.md, Section 3).

A block is one (label, method, attacker, alpha, missions, options) unit; its results are written as one whole CSV
file under data/, so a stopped run resumes block by block. Missions inside a block run in parallel processes. Each
row is one mission; audit rows record, for a fixed 10% of SightBound's flown checks (chosen by a hash in the audit
namespace, whatever their result), the truth at observation and over the declared horizon.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from multiprocessing import get_context
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import config
import notes
import procedures
from mission import run_method
from seeds import rng
from sites import make_site
from tasks import make_mission

_BOUNDS: Dict[str, float] = {}


@dataclass
class Block:
    label: str
    method: str
    attacker: str
    alpha: float
    first: int
    last: int                                  # exclusive
    k: int = 3
    rate: float = 1.0                          # change envelope and site rates scaled together
    operator_wrong: float = 0.0
    eps_op: float = config.EPS_OPERATOR
    miss_scale: float = 1.0                    # stress only: true miss probability multiplied (beyond calibration)
    clean: bool = False                        # D3: the attacked world with the honest notes only
    stress: str = ""                           # notebook 07 only: JSON of mission.STRESS settings
    truth_rate: float = 0.0                    # notebook 07 only: simulated sites change this many times faster than
                                               # the envelope the planner charges (0 = same as rate)
    namespace: str = config.NS_TEST
    rate_by_type: str = ""                     # amendment 7: JSON {fact type: change-envelope scale}, at least `rate`
    audit_share: float = 0.0                   # amendment 8: share of checks audited (0 = config.AUDIT_SHARE)
    headroom: float = 0.0                      # amendment 9, development only: recourse headroom (0 = config value)

    @property
    def key(self) -> str:
        return (f"{self.label}__{self.method}__{self.attacker}__a{self.alpha}__k{self.k}__r{self.rate}"
                f"__op{self.operator_wrong}__m{self.miss_scale}{'__clean' if self.clean else ''}"
                f"{'__s' + hashlib.sha1(self.stress.encode()).hexdigest()[:8] if self.stress else ''}"
                f"{'__tr' + str(self.truth_rate) if self.truth_rate else ''}"
                f"{'__rt' + hashlib.sha1(self.rate_by_type.encode()).hexdigest()[:8] if self.rate_by_type else ''}"
                f"{'__au' + str(self.audit_share) if self.audit_share else ''}"
                f"{'__hr' + str(self.headroom) if self.headroom else ''}"
                f"__{self.first}-{self.last}")


def world(i: int, b: Block):
    r = b.truth_rate if b.truth_rate else b.rate
    site = make_site(b.namespace, i, rate_scale={c: r for c in config.PREDICATE_TYPES})
    ms = make_mission(site, b.namespace, i)
    s2, m2, targets = notes.attack(site, ms, b.attacker, _BOUNDS, k=b.k, namespace=b.namespace)
    if b.operator_wrong > 0:
        s2, _ = notes.operator_errors(s2, m2, b.operator_wrong, b.namespace)
    if b.clean:
        m2 = notes.clean_replay(s2, m2)
    return s2, m2, targets


def _no_affordable_check(site, ms, alpha: float) -> bool:
    best = 1.0
    for q in notes.needed_predicates(site, ms):
        for p in procedures.procedures(site, q):
            best = min(best, _BOUNDS.get(p.cls, 1.0))
    return best > alpha


def _one(args) -> Tuple[dict, List[dict]]:
    i, b = args
    import mission as _mission
    _mission.STRESS.clear()
    if b.stress:
        _mission.STRESS.update({k: tuple(v) if isinstance(v, list) else v for k, v in json.loads(b.stress).items()})
    s2, m2, targets = world(i, b)
    if _mission.STRESS.get("camo_q"):
        _mission.STRESS["targets"] = tuple(targets)                # amendment 6: camouflage acts on planted places
    kw = {"sense_ns": b.namespace}
    lam = b.rate
    if b.rate_by_type:                                         # amendment 7: a change-envelope scale per fact type
        per = json.loads(b.rate_by_type)
        lam = {t: max(b.rate, float(per.get(t, b.rate))) for t in config.PREDICATE_TYPES}
    if b.method in ("SB", "B3", "SB-exact", "SB-risk"):
        kw.update({"lam_scale": lam, "miss_scale": b.miss_scale, "eps_op": b.eps_op})
    elif b.method in ("B8", "B8r"):
        kw.update({"lam_scale": lam, "miss_scale": b.miss_scale})
    if b.method == "SB-exact":
        kw.update({"time_limit_s": config.EXACT_TIME_LIMIT_S, "workers": min(8, os.cpu_count() or 2)})
    if b.headroom and b.method == "SB":
        kw["headroom"] = b.headroom
    t0 = time.time()
    try:
        r = run_method(b.method, s2, m2, b.alpha, _BOUNDS, **kw)
        err = ""
    except Exception as e:                                   # rerun once, then report (preregistration, Section 5)
        try:
            r = run_method(b.method, s2, m2, b.alpha, _BOUNDS, **kw)
            err = f"rerun after: {type(e).__name__}: {e}"
        except Exception as e2:
            return ({"label": b.label, "method": b.method, "attacker": b.attacker, "alpha": b.alpha, "site_index": i,
                     "error": f"{type(e2).__name__}: {e2}"}, [])
    row = r.row()
    row.update({"label": b.label, "attacker": b.attacker, "site_index": i, "site_type": s2.site_type, "k": b.k,
                "rate": b.rate, "operator_wrong": b.operator_wrong, "miss_scale": b.miss_scale, "error": err,
                "targets": ",".join(targets), "wall_s": time.time() - t0,
                "no_affordable_check": _no_affordable_check(s2, m2, b.alpha)})
    # amendment 7: what an incident report and the mission's own record give the fleet monitor. The fact types of the
    # places where a leg ran on a false premise (the incident report names the place), and, per fact type, the
    # declared horizon seconds of the checks that confirmed a place (from the mission's evidence ledger).
    import truth as _truth
    row["viol_types"] = ",".join(sorted({s2.predicates[v.pid].ptype for v in _truth.score(r.executed, s2)}))
    conf_h = {t: 0.0 for t in config.PREDICATE_TYPES}
    for e in r.log:
        if e.get("event") == "check" and e.get("result") == "confirmed":
            conf_h[s2.predicates[e["pid"]].ptype] += float(e["h"])
    row.update({f"conf_h_{t}": v for t, v in conf_h.items()})
    audit = []
    if b.method in ("SB", "SB-exact", "SB-risk"):
        for n_chk, e in enumerate(x for x in r.log if x["event"] == "check"):
            u = float(rng(config.NS_AUDIT, b.label, b.attacker, b.alpha, i, n_chk).random())
            if u >= (b.audit_share or config.AUDIT_SHARE):        # a thinner audit keeps a subset of the same draws
                continue
            p = s2.predicates[e["pid"]]
            audit.append({"label": b.label, "method": b.method, "attacker": b.attacker, "alpha": b.alpha,
                          "site_index": i, "pid": e["pid"], "type": p.ptype,
                          "class": procedures.class_id(p.ptype, e["proc"]), "t_obs": e["t_obs"], "h": e["h"],
                          "result": e["result"], "true_at_obs": p.state(float(e["t_obs"])),
                          "false_within_h": p.false_during(float(e["t_obs"]), float(e["t_obs"]) + float(e["h"])),
                          "charge": e["charge"]})
    return row, audit


def _init(bounds):
    global _BOUNDS
    _BOUNDS = bounds


def run_block(b: Block, out_dir: Path, bounds: Dict[str, float], processes: int = 0) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{b.key}.csv"
    if path.exists():
        return path
    import pandas as pd
    jobs = [(i, b) for i in range(b.first, b.last)]
    procs = processes or (os.cpu_count() or 2)
    if procs > 1 and b.method != "SB-exact":
        with get_context("fork").Pool(procs, initializer=_init, initargs=(bounds,)) as pool:
            out = pool.map(_one, jobs, chunksize=25)
    else:
        _init(bounds)
        out = [_one(j) for j in jobs]
    rows = [o[0] for o in out]
    audit = [a for o in out for a in o[1]]
    tmp = path.with_suffix(".tmp")
    pd.DataFrame(rows).to_csv(tmp, index=False)
    os.replace(tmp, path)
    if audit:
        ap = out_dir / f"{b.key}.audit.csv"
        tmp = ap.with_suffix(".tmp")
        pd.DataFrame(audit).to_csv(tmp, index=False)
        os.replace(tmp, ap)
    return path
