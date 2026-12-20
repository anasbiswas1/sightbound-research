"""Planner fixtures (plan v2, Section 5.5 reuse example; Section 8.3, G1).

reuse_fixture: two legs need the same corridor at minutes 4 and 14; it can be checked only at minutes 3 and 13; a
check lasts at most 5 minutes and costs 0.6% of risk. At alpha = 1% one leg can be kept, at alpha = 2% both, with two
checks. With the second use moved to minute 7, one check at minute 3 serves both for 0.6%.

tiny_instances: small real instances (two tasks, at most two predicates) drawn from development sites, used to check
that CP-SAT finds the same optimum as exhaustive enumeration.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import config
from planning import FixedSupport, Instance, MissionState, Node, Option, build_instance
from tasks import make_mission
from sites import make_site

FX_PID = "corridor_clear:fixture"


def reuse_fixture(alpha: float, second_use_s: int = 840) -> Instance:
    opt = Option("pair", "corridor_clear|pair", 0.006, 6000, 10, 5, 10, (), max_h=300, windows=((180, 180), (780, 780)))
    nodes = [
        Node("T0c0", "task", (0.0, 0.0), (0.0, 0.0), 0, 0, task=0, cand=0, weight=1, value=1000, release=240,
             deadline=240, dur=30, energy=10, req=(FX_PID,)),
        Node("T1c0", "task", (0.0, 0.0), (0.0, 0.0), 0, 0, task=1, cand=0, weight=1, value=1000, release=second_use_s,
             deadline=second_use_s, dur=30, energy=10, req=(FX_PID,)),
    ]
    for k in range(config.CHECK_COPIES):
        nodes.append(Node(f"C:{FX_PID}:{k}", "check", (0.0, 0.0), (0.0, 0.0), 0, 0, pid=FX_PID, copy=k,
                          options=(opt,)))
    inst = Instance(0, (0.0, 0.0), 100000, 0, (0.0, 0.0), int(round(alpha / config.CHARGE_UNIT)), alpha, nodes, {},
                    {FX_PID: 0}, {FX_PID: 0.0}, meta={"fixture": "reuse", "second_use_s": second_use_s})
    return inst.finalize()


def tiny_instances(n: int, bounds: Dict[str, float], alphas=(0.01, 0.02, 0.05), max_preds: int = 2,
                   start: int = 0, same_target: bool = False) -> List[Tuple[str, Instance]]:
    """Two-task instances from development sites whose closure needs at most max_preds predicates. With
    same_target, both tasks use the same target, so the planner must choose between one longer check and two."""
    from mission import new_state
    from tasks import _template
    out = []
    i = start
    while len(out) < n and i < start + 20000:
        site = make_site(config.NS_DEV, 100000 + i)
        mission = make_mission(site, config.NS_DEV, 100000 + i, n_tasks=2)
        for t in mission.tasks:
            t.candidates = t.candidates[:1]
        if same_target:
            t0, t1 = mission.tasks
            t1.kind = t0.kind
            t1.candidates = [_template("T1c0", site, t0.kind, t0.candidates[0].target)]
        a = alphas[i % len(alphas)]
        st = new_state(site, mission, a)
        inst = build_instance(site, mission, st, bounds, options_filter=("pair", "close") if i % 2 else ("pair",))
        preds = {nd.pid for nd in inst.nodes if nd.kind == "check"}
        if 1 <= len(preds) <= max_preds:
            out.append((f"tiny{'S' if same_target else ''}{len(out)}:dev{100000 + i}:a{a}", inst))
        i += 1
    return out
