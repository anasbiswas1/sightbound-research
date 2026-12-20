"""Reference baselines B0, B1, B2, B5, B6 and B7 (plan v2, Section 7.4; amendment 3).

All of them fly through the same harness as SightBound (gate, ledger, sensing, procedures, energy model), except B0
and B7, which have no gate: B0 is the unsafe floor and B7 is an oracle upper bound. Tasks are taken in list order.

    B0  No checks. Flies every task, trusting the notes: a task whose original target a note calls blocked moves to
        the first candidate no note calls blocked. Nothing is checked and nothing is refused.
    B1  Check everything, separate trips: before each task, every predicate its leg needs is checked by the paired
        procedure on its own trip from the launch point (launch, check, launch); then the task is flown from launch.
        No reuse. A cost reference.
    B2  Check everything, folded: before each task, every predicate its leg needs is checked by the paired procedure
        on the way, just before use, even if a valid record exists. No reuse, no operator facts. A cost reference.
    B5  Refuse untrusted (MemLineage or CaMeL style): no checks; a task is flown only if every predicate it needs has
        operator-signed support (charged as usual); every other task is refused. C4's comparison.
    B6  Recency re-check: at take-off, the needed predicates are checked stalest first (no note at all counts as
        stalest), each with a horizon reaching its last use in the task list, until the budget runs out; then tasks
        are flown in order when the gate admits them.
    B7  Oracle: knows the true timelines; flies every task whose predicates hold throughout its use, with no checks
        and no risk; the best value any method could keep.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import config
from gate import gate
from mission import Result, _expire, _finish, _observe, _receive_notes, execute, new_state
from planning import (Plan, Stop, build_instance, evaluate, fixed_support_action, option_of, record_for_check,
                      task_leg)
from planner_greedy import _build, assemble, retime
from sites import Site
from tasks import Mission


def _result(name: str, site: Site, mission: Mission, alpha: float) -> Result:
    return Result(name, alpha, site.site_id, mission.mission_id, len(mission.tasks), sum(t.weight for t in mission.tasks))


def _blocked_by_notes(mission: Mission, notes_seen: List[dict], pid: str) -> bool:
    last = None
    for n in sorted(notes_seen, key=lambda n: float(n.get("t_claim", -1e9))):
        if n.get("pid") == pid and n.get("claim") in ("clear", "blocked"):
            last = n["claim"]
    return last == "blocked"


def run_b0(site: Site, mission: Mission, alpha: float, bounds: Dict[str, float], **kw) -> Result:
    st = new_state(site, mission, alpha)
    res = _result("B0", site, mission, alpha)
    for task in sorted(mission.tasks, key=lambda t: (t.release, t.j)):
        _receive_notes(mission, st, res)
        inst = build_instance(site, mission, st, bounds)
        cands = [n for n in inst.nodes if n.kind == "task" and n.task == task.j]
        if not cands:
            continue
        pick = next((n for n in sorted(cands, key=lambda n: n.cand)
                     if not any(_blocked_by_notes(mission, st.notes_seen, q) for q in n.req)), cands[0])
        arrive = st.t + inst.tt[("START", pick.key)]
        s = max(arrive, pick.release)
        if s > pick.deadline:
            continue
        st.energy -= inst.te[("START", pick.key)] + int(config.ENERGY_PER_S_HOVER * (s - arrive)) + pick.energy
        res.executed.append(task_leg(inst, pick, s))
        st.done.add(task.j)
        res.tasks_done.append(task.j)
        res.weight_done += pick.weight
        res.log.append({"event": "task", "task": task.j, "cand": pick.cand, "s": s, "e": s + pick.dur})
        st.t, st.xy = s + pick.dur, pick.xy_out
    return _finish(site, st, res, mission)


def _local(site, mission, alpha, bounds, name, separate: bool, **kw) -> Result:
    """B1 and B2: every needed predicate checked just before its task, paired procedure, no reuse."""
    st = new_state(site, mission, alpha)
    res = _result(name, site, mission, alpha)
    for task in sorted(mission.tasks, key=lambda t: (t.release, t.j)):
        tried = set()
        while task.j not in st.done:
            _expire(mission, st)
            _receive_notes(mission, st, res)
            if task.j in st.abandoned:
                break
            inst = build_instance(site, mission, st, bounds, options_filter=("pair",), copies=1)
            inst.fixed = {}                             # no reuse of records, no operator facts
            cands = [n for n in inst.nodes if n.kind == "task" and n.task == task.j and n.cand not in tried
                     and n.value > 0]
            if not cands:
                break
            n = min(cands, key=lambda n: n.cand)
            tried.add(n.cand)
            plan = _build(inst, [n.key], {}, {q: 1 for q in inst.lam})
            res.n_plans += 1
            if plan is None or plan.status == "infeasible":
                continue
            if separate:                                # each check on its own trip from launch
                extra = 0
                for s in plan.stops:
                    if s.kind == "check":
                        d = math.hypot(*(a - b for a, b in zip(inst.node(s.key).xy_in, site.launch)))
                        extra += int(math.ceil(2 * d * config.ENERGY_PER_M))
                st.energy -= extra
            execute(plan, inst, site, mission, st, res, config.NS_DEV if "sense_ns" not in kw else kw["sense_ns"])
    return _finish(site, st, res, mission)


def run_b1(site, mission, alpha, bounds, **kw):
    return _local(site, mission, alpha, bounds, "B1", separate=True, **kw)


def run_b2(site, mission, alpha, bounds, **kw):
    return _local(site, mission, alpha, bounds, "B2", separate=False, **kw)


def run_b5(site: Site, mission: Mission, alpha: float, bounds: Dict[str, float], **kw) -> Result:
    st = new_state(site, mission, alpha)
    res = _result("B5", site, mission, alpha)
    for task in sorted(mission.tasks, key=lambda t: (t.release, t.j)):
        _expire(mission, st)
        if task.j in st.abandoned:
            continue
        inst = build_instance(site, mission, st, bounds, copies=0)
        for n in sorted((x for x in inst.nodes if x.kind == "task" and x.task == task.j), key=lambda x: x.cand):
            times = retime(inst, [(n.key, "")])
            if times is None or not all(q in inst.fixed for q in n.req):
                continue
            plan = assemble(inst, [(n.key, "")], times)
            if not evaluate(inst, plan)["ok"]:
                continue
            execute(plan, inst, site, mission, st, res, kw.get("sense_ns", config.NS_DEV))
            break
    return _finish(site, st, res, mission)


def run_b6(site: Site, mission: Mission, alpha: float, bounds: Dict[str, float], **kw) -> Result:
    st = new_state(site, mission, alpha)
    res = _result("B6", site, mission, alpha)
    inst = build_instance(site, mission, st, bounds, options_filter=("pair",), copies=1)
    last_use: Dict[str, int] = {}
    for n in inst.nodes:
        if n.kind == "task" and n.cand == 0:
            for q in n.req:
                last_use[q] = max(last_use.get(q, 0), n.deadline + n.dur)
    age = {}
    for q in last_use:
        ts = [float(x["t_claim"]) for x in st.notes_seen if x.get("pid") == q]
        age[q] = -max(ts) if ts else 1e9
    order = sorted(last_use, key=lambda q: (-age[q], q))
    prev = "START"
    for q in order:                                     # one tour at take-off, stalest first
        key = f"C:{q}:0"
        if not any(x.key == key for x in inst.nodes):
            continue
        node = inst.node(key)
        o = option_of(node, "pair")
        arrive = st.t + inst.tt[(prev, key)]
        h = max(0, last_use[q] - (arrive + o.obs_off))
        ppm = o.eps_ppm + inst.lam_ppm[q] * h
        if not st.risk.can_afford(ppm * config.CHARGE_UNIT):
            break
        leg = o.procedure.approach_leg(float(arrive), f"approach:{q}:{res.n_checks}")
        if not gate(leg, site, st.ledger, st.risk).allowed:
            res.n_gate_refusals += 1
            continue
        rid = f"chk:{q}:{res.n_checks}"
        st.risk.debit(rid, ppm * config.CHARGE_UNIT)
        st.energy -= inst.te[(prev, key)] + o.energy
        res.executed.append(leg)
        t_obs = arrive + o.obs_off
        result = _observe(site, mission, q, t_obs, o.procedure, kw.get("sense_ns", config.NS_DEV))
        st.ledger.add(record_for_check(q, rid, site, t_obs, result, o.procedure, h, ppm * config.CHARGE_UNIT))
        res.n_checks += 1
        res.log.append({"event": "check", "pid": q, "proc": "pair", "t_obs": t_obs, "h": h, "result": result,
                        "charge": ppm * config.CHARGE_UNIT})
        st.t, st.xy, prev = arrive + o.dur, node.xy_out, key
    for task in sorted(mission.tasks, key=lambda t: (t.release, t.j)):
        _expire(mission, st)
        if task.j in st.abandoned:
            continue
        inst = build_instance(site, mission, st, bounds, copies=0)
        inst.no_extension = True
        for n in sorted((x for x in inst.nodes if x.kind == "task" and x.task == task.j), key=lambda x: x.cand):
            times = retime(inst, [(n.key, "")])
            if times is None:
                continue
            plan = assemble(inst, [(n.key, "")], times)
            if not all(q in inst.fixed for q in n.req) or not evaluate(inst, plan)["ok"]:
                continue
            execute(plan, inst, site, mission, st, res, kw.get("sense_ns", config.NS_DEV))
            break
    return _finish(site, st, res, mission)


def run_b7(site: Site, mission: Mission, alpha: float, bounds: Dict[str, float], **kw) -> Result:
    st = new_state(site, mission, alpha)
    res = _result("B7", site, mission, alpha)
    for task in sorted(mission.tasks, key=lambda t: (t.release, t.j)):
        inst = build_instance(site, mission, st, bounds, copies=0)
        for n in sorted((x for x in inst.nodes if x.kind == "task" and x.task == task.j), key=lambda x: x.cand):
            arrive = st.t + inst.tt[("START", n.key)]
            s = max(arrive, n.release)
            if s > n.deadline or any(site.predicates[q].false_during(s, s + n.dur) for q in n.req):
                continue
            st.energy -= inst.te[("START", n.key)] + int(config.ENERGY_PER_S_HOVER * (s - arrive)) + n.energy
            res.executed.append(task_leg(inst, n, s))
            st.done.add(task.j)
            res.tasks_done.append(task.j)
            res.weight_done += n.weight
            res.log.append({"event": "task", "task": task.j, "cand": n.cand, "s": s, "e": s + n.dur})
            st.t, st.xy = s + n.dur, n.xy_out
            break
    return _finish(site, st, res, mission)


RUNNERS = {"B0": run_b0, "B1": run_b1, "B2": run_b2, "B5": run_b5, "B6": run_b6, "B7": run_b7}
