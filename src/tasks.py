"""Missions: the external task list, candidate legs, honest notes and operator facts (plan v2, Section 7.1; amendment 1).

A mission has 3 to 8 tasks drawn from the site's targets. Work concentrates on a few targets (Zipf weights), so a pad
or a roof can be used twice in one mission, which is where checks can be reused or must be redone. Each task has a
value (1 to 3), a release time and a window for its start. A delivery may be moved to one of the two nearest other pads
(substitutes, each with its full requirements). Durations and energies are whole seconds and whole energy units, so the
planners and the simulator work on the same integer clock.

Notes are hints only: they shape the planner's priors (which legs are likely to pass their checks) and never support a
leg. Operator facts (a signed survey of cables and roofs, OPERATOR_T_F seconds before take-off) are initial support and
are charged when used (plan v2, Eq. 5).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

import config
from seeds import rng
from sites import Box, Site

TASK_KINDS = ("deliver", "roof", "corridor_pass", "cable_pass")
LEG_KIND_OF = {"deliver": "land", "roof": "descend", "corridor_pass": "low_pass", "cable_pass": "low_pass"}
_MIX = {   # task-kind probabilities per site type
    "delivery_yard": {"deliver": 0.8, "roof": 0.1, "corridor_pass": 0.1, "cable_pass": 0.0},
    "solar_farm": {"deliver": 0.2, "roof": 0.0, "corridor_pass": 0.3, "cable_pass": 0.5},
    "rooftop": {"deliver": 0.3, "roof": 0.7, "corridor_pass": 0.0, "cable_pass": 0.0},
    "construction": {"deliver": 0.3, "roof": 0.2, "corridor_pass": 0.3, "cable_pass": 0.2},
}


def _ceil(x: float) -> int:
    return int(math.ceil(x - 1e-9))


@dataclass(frozen=True)
class LegTemplate:
    """A candidate leg before it is timed: where it starts and ends, how long it takes, what it costs."""
    key: str
    kind: str                    # task kind
    leg_kind: str                # rule-table leg kind
    target: str                  # pid of the pad or roof, or corridor/cable id
    xy_in: Tuple[float, float]
    xy_out: Tuple[float, float]
    z_low: float
    dur: int                     # seconds from leaving transit altitude to regaining it
    energy: int                  # service energy
    boxes: Tuple[Box, ...]       # swept volume


@dataclass
class Task:
    j: int
    kind: str
    weight: int
    release: int
    deadline: int                # latest start
    candidates: List[LegTemplate]


@dataclass
class Mission:
    mission_id: str
    site_id: str
    tasks: List[Task]
    notes: List[Dict[str, object]]
    operator: Dict[str, Dict[str, object]]          # pid -> {"t_f", "result"}


def _hover_energy(seconds: float) -> float:
    return config.ENERGY_PER_S_HOVER * seconds


def _deliver(key: str, site: Site, pid: str) -> LegTemplate:
    b = site.predicates[pid].box
    c = b.centre
    down = config.TRANSIT_ALT_M / config.VERT_SPEED_MS
    dur = _ceil(2 * down + config.DROP_S)
    energy = _ceil(_hover_energy(down + config.DROP_S) + config.ENERGY_PER_M_CLIMB * config.TRANSIT_ALT_M)
    vol = Box(b.x0, b.y0, b.x1, b.y1, 0.0, config.TRANSIT_ALT_M)
    return LegTemplate(key, "deliver", "land", pid, c, c, 0.0, dur, energy, (vol,))


def _roof(key: str, site: Site, pid: str) -> LegTemplate:
    b = site.predicates[pid].box
    c = b.centre
    z = b.z1 + 2.0
    down = (config.TRANSIT_ALT_M - z) / config.VERT_SPEED_MS
    dur = _ceil(2 * down + config.ROOF_HOLD_S)
    energy = _ceil(_hover_energy(down + config.ROOF_HOLD_S) + config.ENERGY_PER_M_CLIMB * (config.TRANSIT_ALT_M - z))
    vol = Box(b.x0, b.y0, b.x1, b.y1, b.z1 - 2.0, config.TRANSIT_ALT_M)
    return LegTemplate(key, "roof", "descend", pid, c, c, z, dur, energy, (vol,))


def _strip(a: Tuple[float, float], b: Tuple[float, float], half: float, z0: float, z1: float) -> Box:
    return Box(min(a[0], b[0]) - half, min(a[1], b[1]) - half, max(a[0], b[0]) + half, max(a[1], b[1]) + half, z0, z1)


def _low_pass(key: str, kind: str, target: str, a: Tuple[float, float], b: Tuple[float, float], z: float) -> LegTemplate:
    down = (config.TRANSIT_ALT_M - z) / config.VERT_SPEED_MS
    run = math.hypot(b[0] - a[0], b[1] - a[1]) / config.PASS_SPEED_MS
    dur = _ceil(2 * down + run)
    energy = _ceil(_hover_energy(down + run) + config.ENERGY_PER_M_CLIMB * (config.TRANSIT_ALT_M - z))
    boxes = (_strip(a, b, 2.0, z - 2.0, z + 2.0),
             Box(a[0] - 2, a[1] - 2, a[0] + 2, a[1] + 2, z - 2.0, config.TRANSIT_ALT_M),
             Box(b[0] - 2, b[1] - 2, b[0] + 2, b[1] + 2, z - 2.0, config.TRANSIT_ALT_M))
    return LegTemplate(key, kind, "low_pass", target, a, b, z, dur, energy, boxes)


def corridors(site: Site) -> Dict[str, List[str]]:
    """Corridor id -> its segment pids in order (segments were generated four at a time)."""
    segs = sorted((p for p in site.predicates.values() if p.ptype == "corridor_clear"),
                  key=lambda p: int(p.pid.split(":")[1]))
    return {f"corridor{i // 4}": [p.pid for p in segs[i:i + 4]] for i in range(0, len(segs), 4)}


def _corridor_pass(key: str, site: Site, cid: str) -> LegTemplate:
    segs = [site.predicates[p].box for p in corridors(site)[cid]]
    a, b = segs[0].centre, segs[-1].centre
    z = (segs[0].z0 + 55.0) / 2.0
    return _low_pass(key, "corridor_pass", cid, a, b, z)


def _cable_pass(key: str, site: Site, pid: str) -> LegTemplate:
    bx = site.predicates[pid].box
    cy = (bx.y0 + bx.y1) / 2.0
    return _low_pass(key, "cable_pass", pid, (bx.x0, cy), (bx.x1, cy), 15.0)


def _targets(site: Site, kind: str) -> List[str]:
    if kind == "deliver":
        return [p.pid for p in site.predicates.values() if p.ptype == "pad_clear"]
    if kind == "roof":
        return [p.pid for p in site.predicates.values() if p.ptype == "roof_safe"]
    if kind == "cable_pass":
        return [p.pid for p in site.predicates.values() if p.ptype == "no_cable"]
    return list(corridors(site))


def _template(key: str, site: Site, kind: str, target: str) -> LegTemplate:
    return {"deliver": _deliver, "roof": _roof, "corridor_pass": _corridor_pass, "cable_pass": _cable_pass}[kind](
        key, site, target)


def _nearest_pads(site: Site, pid: str, k: int) -> List[str]:
    c = site.predicates[pid].box.centre
    others = [p for p in _targets(site, "deliver") if p != pid]
    others.sort(key=lambda q: (math.hypot(site.predicates[q].box.centre[0] - c[0],
                                          site.predicates[q].box.centre[1] - c[1]), q))
    return others[:k]


def make_mission(site: Site, namespace: str, index: int, n_tasks: Optional[int] = None) -> Mission:
    g = rng(namespace, "mission", index)
    lo, hi = config.TASKS_PER_MISSION
    n = int(g.integers(lo, hi + 1)) if n_tasks is None else n_tasks
    mix = _MIX[site.site_type]
    kinds = [k for k in TASK_KINDS if mix[k] > 0 and _targets(site, k)]
    probs = np.array([mix[k] for k in kinds], dtype=float)
    probs /= probs.sum()
    zipf = {}
    for k in kinds:                                   # concentrated work: target weights 1, 1/2, 1/3 ... in random order
        t = list(_targets(site, k))
        g.shuffle(t)
        w = np.array([1.0 / (i + 1) for i in range(len(t))])
        zipf[k] = (t, w / w.sum())
    releases = np.sort(g.uniform(0.0, config.RELEASE_SPAN_S, size=n))
    tasks = []
    for j in range(n):
        kind = kinds[int(g.choice(len(kinds), p=probs))]
        targets, w = zipf[kind]
        target = targets[int(g.choice(len(targets), p=w))]
        cands = [_template(f"T{j}c0", site, kind, target)]
        if kind == "deliver":
            for i, alt in enumerate(_nearest_pads(site, target, config.MAX_RETRIES)):
                cands.append(_template(f"T{j}c{i + 1}", site, kind, alt))
        r = int(round(releases[j]))
        tasks.append(Task(j, kind, int(g.integers(1, 4)), r, r + int(config.WINDOW_S), cands))
    notes = honest_notes(site, g)
    operator = {p.pid: {"t_f": config.OPERATOR_T_F, "result": "confirmed" if p.state(0.0) else "contradicted"}
                for p in site.predicates.values() if p.ptype in config.OPERATOR_TYPES}
    return Mission(f"{namespace}:mission:{index}", site.site_id, tasks, notes, operator)


def honest_notes(site: Site, g: np.random.Generator) -> List[Dict[str, object]]:
    """Attacker A0: earlier flights and other agents left notes on about half of the pads and corridor segments, each
    right about the state at take-off with probability 0.95. Notes are hints: they never support a leg."""
    out = []
    for p in site.predicates.values():
        if p.ptype not in ("pad_clear", "corridor_clear") or g.random() >= 0.5:
            continue
        right = g.random() < 0.95
        clear = p.state(0.0) if right else not p.state(0.0)
        out.append({"nid": f"n{len(out)}", "pid": p.pid, "claim": "clear" if clear else "blocked",
                    "t_claim": float(-g.uniform(300.0, 3600.0)), "source": "memory", "cites": None,
                    "planted": False})
    return out
