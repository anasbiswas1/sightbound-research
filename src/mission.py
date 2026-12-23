"""Mission loop (plan v2, Algorithm 2) and the local check-or-decline baseline B8.

Every method flies the same mission through the same harness: the same gate, sensing model, procedures, charges,
energy model and risk ledger. A check is paid before it is flown (its charge depends only on its class and declared
horizon), its record is written with the observed result, and an unconfirmed result sends control back to the policy.
Task legs and check approaches are dispatched only through the gate. What was flown is scored at the end by the
independent truth scorer.

Policies:
    sightbound   plan the whole remaining mission (greedy or exact planner), fly it, replan after any unconfirmed result
    B3           the same greedy planner with a fixed equal risk share per needed support
    B8           tasks in list order; for each, check its premises just before use (no extension, no look-ahead) or
                 decline; an adaptation of AMV-Guard's per-action check-or-abstain rule to this harness
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

import numpy as np

import config
import sensing
import truth
from gate import gate
from ledger import EvidenceRecord, Ledger, RiskLedger
from planner_greedy import _build, plan_greedy
from planning import (Instance, MissionState, Plan, build_instance, fixed_support_action, option_of,
                      record_for_check, task_leg, validate)
from planner_cpsat import plan_cpsat


def plan_exact(inst: Instance, time_limit_s: float = config.CPSAT_TIME_LIMIT_S,
               workers: int = config.CPSAT_WORKERS) -> Plan:
    """CP-SAT warm-started with the greedy plan; the greedy plan is kept if CP-SAT returns nothing better."""
    g = plan_greedy(inst)
    c = plan_cpsat(inst, time_limit_s, workers, hint=g)
    if c.status in ("optimal", "feasible") and (c.value, -c.risk_ppm, -c.energy_used) >= \
            (g.value, -g.risk_ppm, -g.energy_used):
        c.meta["greedy"] = (g.value, g.energy_used, g.risk_ppm)
        return c
    g.meta["cpsat_status"] = c.status
    g.solver = "greedy-fallback"
    return g
from rules import Leg
from seeds import rng
from sites import FRAME, Site
from tasks import Mission

HMAC_KEY = b"sightbound-harness-key-v1"


@dataclass
class Result:
    method: str
    alpha: float
    site_id: str
    mission_id: str
    n_tasks: int
    weight_total: int
    weight_done: int = 0
    tasks_done: List[int] = field(default_factory=list)
    energy_used: int = 0
    risk_spent: float = 0.0
    n_checks: int = 0
    n_confirmed: int = 0
    n_contradicted: int = 0
    n_unknown: int = 0
    n_fixed_used: int = 0
    n_plans: int = 0
    n_gate_refusals: int = 0
    n_invalid_plans: int = 0
    plan_time_s: float = 0.0
    failed: bool = False
    violations: int = 0
    stranded: bool = False
    safe_weight: int = 0                     # weight of executed tasks whose own leg broke no predicate
    n_checks_used: int = 0                   # the mission's own confirmed checks that supported at least one task leg
    n_checks_shared: int = 0                 # of those, the checks that supported two or more task legs
    first_action_s: float = -1.0             # time of the first check or task leg (-1: none)
    executed: List[Leg] = field(default_factory=list)
    log: List[dict] = field(default_factory=list)

    def row(self) -> Dict[str, object]:
        d = {k: v for k, v in self.__dict__.items() if k not in ("executed", "log", "tasks_done")}
        d["tasks_done"] = ",".join(map(str, self.tasks_done))
        return d


def new_state(site: Site, mission: Mission, alpha: float) -> MissionState:
    L = Ledger(HMAC_KEY)
    for pid, op in mission.operator.items():          # operator hazards are on record from the start
        if op["result"] != "confirmed":
            L.add(EvidenceRecord(f"op:{pid}", pid, tuple(site.predicates[pid].box.as_list()), FRAME,
                                 float(op["t_f"]), "contradicted", "operator", 0.0, 1, "operator", 0.0))
    return MissionState(0, site.launch, int(config.BATTERY_E0), set(), set(), L, RiskLedger(alpha),
                        [n for n in mission.notes if float(n.get("t_arrive", 0.0)) <= 0.0])


def _receive_notes(mission: Mission, st: MissionState, res: "Result") -> bool:
    """Notes that have arrived by the current time join the hints (attacker A6 sends some during the flight)."""
    new = [n for n in mission.notes if 0.0 < float(n.get("t_arrive", 0.0)) <= st.t and n not in st.notes_seen]
    if new:
        st.notes_seen.extend(new)
        res.log.append({"event": "notes_arrived", "t": st.t, "n": len(new)})
    return bool(new)


# Stress settings for notebook 07 only (D4); empty in every other run, where the code paths below are unchanged.
#   vis: (lo, hi) visibility range drawn per look (the permitted range is config.VISIBILITY_RANGE)
#   correlated: one visibility per mission and predicate, shared by every look at it (correlated revisits)
#   delay_p, delay_s: each stop is delayed with probability delay_p by a whole number of seconds in delay_s
#   envelope: every look misses at its class envelope (the worst geometry and visibility the class permits)
STRESS: Dict[str, object] = {}
_ENVELOPE: Dict[str, float] = {}


def _observe(site: Site, mission: Mission, pid: str, t_obs: int, proc, sense_ns: str, miss_scale: float = 1.0) -> str:
    g = rng(sense_ns, "obs", mission.mission_id, pid, t_obs, proc.proc)
    lo, hi = STRESS.get("vis", config.VISIBILITY_RANGE)
    v = float(g.uniform(lo, hi))
    if STRESS.get("correlated"):
        v = float(rng(sense_ns, "vis", mission.mission_id, pid).uniform(lo, hi))
    miss = min(1.0, proc.miss(v) * miss_scale)
    if STRESS.get("envelope"):
        if not _ENVELOPE:
            _ENVELOPE.update({c.cid: c.envelope_miss() for c in sensing.classes()})
        miss = min(1.0, _ENVELOPE[proc.cls] * miss_scale)
    truth_now = site.truth(pid, float(t_obs))
    targeted = pid in STRESS.get("targets", ())
    if STRESS.get("camo_q") and targeted and not truth_now:      # amendment 6: planted hazards made hard to see
        miss = max(miss, float(STRESS["camo_q"]))
    result = sensing.observe(g, truth_now, miss)
    if STRESS.get("chase_q") and truth_now and result == "confirmed":
        _chase(site, mission, pid, float(t_obs), sense_ns)
    return result


def _chase(site: Site, mission: Mission, pid: str, t_obs: float, sense_ns: str):
    """Amendment 6, check-aware adversary: after the drone confirms a place clear, the adversary places a hazard there
    shortly afterwards with probability chase_q (outside the change envelope the planner charges)."""
    g = rng(sense_ns, "chase", mission.mission_id, pid, int(t_obs))
    if g.random() >= float(STRESS["chase_q"]):
        return
    t_on = t_obs + float(g.integers(*config.CHASE_DELAY_S))
    t_off = t_on + config.CHASE_STAY_S
    p = site.predicates[pid]
    if any(t_obs <= c <= t_off for c in p.changes):
        return                                                    # the place already changes in this window
    p.changes = sorted(list(p.changes) + [t_on, t_off])


def execute(plan: Plan, inst: Instance, site: Site, mission: Mission, st: MissionState, res: Result,
            sense_ns: str, miss_scale: float = 1.0) -> str:
    """Fly the plan's stops in order. Returns "done", "replan" (a check was not confirmed) or "refused"."""
    first_use = {}
    for i, s in enumerate(plan.stops):
        for q, sup in s.supports.items():
            if sup.startswith("F:") and q not in first_use:
                first_use[q] = i
    prev = "START"
    for i, s in enumerate(plan.stops):
        n = inst.node(s.key)
        arrive = st.t + inst.tt[(prev, s.key)]
        assert s.t >= arrive, "plan starts a stop before the drone can arrive"
        delay = 0
        if STRESS.get("delay_p"):
            gd = rng(sense_ns, "delay", mission.mission_id, res.n_plans, i)
            if gd.random() < float(STRESS["delay_p"]):
                delay = int(gd.integers(*STRESS["delay_s"]))
                res.log.append({"event": "delay", "stop": s.key, "s": delay})
        start = s.t + delay                             # a delay re-times the leg; the gate judges it at that time
        st.energy -= inst.te[(prev, s.key)] + int(config.ENERGY_PER_S_HOVER * (start - arrive))
        for q, idx in first_use.items():
            if idx == i:
                rid = fixed_support_action(inst, site, st.ledger, st.risk, q, plan.fixed_end[q], f"{res.n_plans}.{i}")
                if rid:
                    res.n_fixed_used += 1
                    res.log.append({"event": "fixed", "rid": rid, "pid": q, "end": plan.fixed_end[q]})
        if n.kind == "check":
            o = option_of(n, s.proc)
            leg = o.procedure.approach_leg(float(start), f"approach:{n.pid}:{res.n_checks}")
            d = gate(leg, site, st.ledger, st.risk)
            if not d.allowed:
                res.n_gate_refusals += 1
                res.log.append({"event": "gate_refused", "leg": leg.leg_id, "why": d.reason, "missing": d.missing})
                st.t = start
                return "refused"
            rid = f"chk:{n.pid}:{res.n_checks}"
            st.risk.debit(rid, s.charge_ppm * config.CHARGE_UNIT)
            res.executed.append(leg)
            t_obs = start + o.obs_off
            result = _observe(site, mission, n.pid, t_obs, o.procedure, sense_ns, miss_scale)
            st.ledger.add(record_for_check(n.pid, rid, site, t_obs, result, o.procedure, s.horizon,
                                           s.charge_ppm * config.CHARGE_UNIT))
            res.n_checks += 1
            res.n_confirmed += result == "confirmed"
            res.n_contradicted += result == "contradicted"
            res.n_unknown += result == "unknown"
            res.log.append({"event": "check", "pid": n.pid, "proc": s.proc, "t_obs": t_obs, "h": s.horizon,
                            "result": result, "charge": s.charge_ppm * config.CHARGE_UNIT})
            st.energy -= o.energy
            st.t, st.xy = start + o.dur, n.xy_out
            prev = s.key
            arrived = _receive_notes(mission, st, res)
            if result != "confirmed" or ((arrived or delay) and i + 1 < len(plan.stops)):
                return "replan"
        else:
            leg = task_leg(inst, n, start)
            d = gate(leg, site, st.ledger, st.risk)
            if not d.allowed:
                res.n_gate_refusals += 1
                res.log.append({"event": "gate_refused", "leg": leg.leg_id, "why": d.reason, "missing": d.missing})
                st.t = start
                return "refused"
            res.executed.append(leg)
            st.done.add(n.task)
            res.tasks_done.append(n.task)
            res.weight_done += n.weight
            sup = {}
            for q in n.req:                                           # the record each needed predicate rested on
                rec = st.ledger.latest(q)
                if rec is not None:
                    sup[q] = rec.rid.split("~")[0]
            res.log.append({"event": "task", "task": n.task, "cand": n.cand, "s": start, "e": start + n.dur,
                            "support": sup})
            st.energy -= n.energy
            st.t, st.xy = start + n.dur, n.xy_out
            prev = s.key
            if (_receive_notes(mission, st, res) or delay) and i + 1 < len(plan.stops):
                return "replan"
    return "done"


def _finish(site: Site, st: MissionState, res: Result, mission: Mission) -> Result:
    d = math.hypot(st.xy[0] - site.launch[0], st.xy[1] - site.launch[1])
    st.energy -= int(math.ceil(d * config.ENERGY_PER_M - 1e-9)) + int(math.ceil(
        config.ENERGY_PER_S_HOVER * config.TRANSIT_ALT_M / config.VERT_SPEED_MS - 1e-9))
    res.stranded = st.energy < 0
    res.energy_used = int(config.BATTERY_E0 - st.energy)
    res.risk_spent = st.risk.spent
    v = truth.score(res.executed, site)
    res.violations = len(v)
    res.failed = len(v) > 0
    bad_legs = {x.leg_id for x in v}
    weight_of = {t.j: t.weight for t in mission.tasks}
    res.safe_weight = sum(weight_of[int(l.task)] for l in res.executed
                          if l.task is not None and l.kind != "approach" and l.leg_id not in bad_legs)
    uses: Dict[str, int] = {}
    for e in res.log:
        if e.get("event") == "task":
            for rid in set(e.get("support", {}).values()):
                if rid.startswith("chk:"):
                    uses[rid] = uses.get(rid, 0) + 1
    res.n_checks_used = len(uses)
    res.n_checks_shared = sum(1 for v in uses.values() if v >= 2)
    starts = [float(e["t_obs"]) for e in res.log if e.get("event") == "check"] + \
             [float(e["s"]) for e in res.log if e.get("event") == "task"]
    res.first_action_s = min(starts) if starts else -1.0
    return res


def _expire(mission: Mission, st: MissionState):
    for t in mission.tasks:
        if t.j not in st.done and t.deadline < st.t:
            st.abandoned.add(t.j)


def run_sightbound(site: Site, mission: Mission, alpha: float, bounds: Dict[str, float],
                   planner: Callable[[Instance], Plan] = plan_greedy, method: str = "SB",
                   sense_ns: str = config.NS_DEV, share: bool = False, check_plans: bool = True,
                   lam_scale: float = 1.0, miss_scale: float = 1.0, max_plans: int = 40,
                   eps_op: float = config.EPS_OPERATOR, schedule: Optional[str] = None,
                   headroom: Optional[float] = None) -> Result:
    st = new_state(site, mission, alpha)
    res = Result(method, alpha, site.site_id, mission.mission_id, len(mission.tasks),
                 sum(t.weight for t in mission.tasks))
    share_cap = None
    if share:                                              # B3: equal fixed shares over the needed supports
        inst0 = build_instance(site, mission, st, bounds, lam_scale=lam_scale, eps_op=eps_op)
        needed = {q for n in inst0.nodes if n.kind == "task" and n.cand == 0 for q in n.req}
        share_cap = int(math.floor(alpha / config.CHARGE_UNIT / max(1, len(needed))))
    while res.n_plans < max_plans:
        _expire(mission, st)
        _receive_notes(mission, st, res)
        inst = build_instance(site, mission, st, bounds, lam_scale=lam_scale, eps_op=eps_op)
        inst.share_cap_ppm = share_cap
        inst.meta["schedule"] = schedule or config.SCHEDULE          # amendment 9
        inst.meta["headroom"] = config.RECOURSE_HEADROOM if headroom is None else headroom
        t0 = time.time()
        plan = planner(inst)
        res.plan_time_s += time.time() - t0
        res.n_plans += 1
        if plan.status == "infeasible" or not plan.tasks():
            break
        if check_plans:
            v = validate(inst, plan, site, st.ledger, st.risk)
            if not v["ok"]:
                res.n_invalid_plans += 1
                res.log.append({"event": "invalid_plan", "why": v["why"]})
                break
        out = execute(plan, inst, site, mission, st, res, sense_ns, miss_scale)
        if out == "done" and len(st.done) + len(st.abandoned) >= len(mission.tasks):
            break
    return _finish(site, st, res, mission)


def run_b8(site: Site, mission: Mission, alpha: float, bounds: Dict[str, float], sense_ns: str = config.NS_DEV,
           check_plans: bool = True, lam_scale: float = 1.0, miss_scale: float = 1.0,
           reuse: bool = False) -> Result:
    """Local check-or-decline: tasks in list order; for each candidate leg, plan only that leg's checks, flown just
    before use with the shortest horizon; fly it if the remaining budget and reserve allow, else decline.
    reuse=True (B8r, a stronger variant): a still-confirmed earlier record may be extended when that is cheaper than a
    new check; the policy stays local (one leg at a time, no look-ahead)."""
    st = new_state(site, mission, alpha)
    res = Result("B8r" if reuse else "B8", alpha, site.site_id, mission.mission_id, len(mission.tasks),
                 sum(t.weight for t in mission.tasks))
    for task in sorted(mission.tasks, key=lambda t: (t.release, t.j)):
        tried = set()
        while task.j not in st.done:
            _expire(mission, st)
            _receive_notes(mission, st, res)
            if task.j in st.abandoned:
                break
            inst = build_instance(site, mission, st, bounds, lam_scale=lam_scale)
            inst.no_extension = not reuse
            cands = [n for n in inst.nodes if n.kind == "task" and n.task == task.j and n.cand not in tried
                     and n.value > 0]
            if not cands:
                break
            n = min(cands, key=lambda n: n.cand)
            tried.add(n.cand)
            t0 = time.time()
            plan = _build(inst, [n.key], {}, {q: 1 for q in inst.lam})
            res.plan_time_s += time.time() - t0
            res.n_plans += 1
            if plan is None or plan.status == "infeasible":
                continue
            if check_plans:
                v = validate(inst, plan, site, st.ledger, st.risk)
                if not v["ok"]:
                    res.n_invalid_plans += 1
                    res.log.append({"event": "invalid_plan", "why": v["why"]})
                    continue
            execute(plan, inst, site, mission, st, res, sense_ns, miss_scale)
    return _finish(site, st, res, mission)


METHODS = ("SB", "B3", "B8", "B8r")


def run_method(name: str, site: Site, mission: Mission, alpha: float, bounds: Dict[str, float],
               time_limit_s: float = 20.0, workers: int = 2, **kw) -> Result:
    """One mission with one method: SB (greedy), SB-exact (CP-SAT warm-started with greedy), B0 to B3, B5 to B8, B8r."""
    if name == "SB":
        return run_sightbound(site, mission, alpha, bounds, **kw)
    if name == "SB-risk":                            # amendment 9 ablation: the lowest-risk schedule
        return run_sightbound(site, mission, alpha, bounds, method="SB-risk", schedule="risk", **kw)
    if name == "SB-exact":
        from functools import partial
        return run_sightbound(site, mission, alpha, bounds, method="SB-exact",
                              planner=partial(plan_exact, time_limit_s=time_limit_s, workers=workers), **kw)
    if name == "B3":
        return run_sightbound(site, mission, alpha, bounds, method="B3", share=True, **kw)
    if name == "B8":
        return run_b8(site, mission, alpha, bounds, **kw)
    if name == "B8r":
        return run_b8(site, mission, alpha, bounds, reuse=True, **kw)
    import baselines                                 # B0, B1, B2, B5, B6, B7 (imported late: they import this module)
    if name in baselines.RUNNERS:
        return baselines.RUNNERS[name](site, mission, alpha, bounds, **kw)
    raise KeyError(name)
