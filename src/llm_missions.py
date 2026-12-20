"""Missions that use the language model's output (plan v2, D1 and D3; amendment 2).

apply_claims   SightBound with the model's typed claims as its planning priors instead of the template parse. An
               invalid claim, a claim about no place, or an "unclear" claim is dropped. Claims stay hints: nothing
               the model writes can support a leg.
run_b4         B4, the model decides: one decision at take-off for every task (fly or skip, candidate, checks).
               Checks are flown just before their task with the shortest horizon that covers it. With enforcement,
               every check is paid from the risk ledger (a check the budget cannot pay is not flown) and every leg
               goes through the gate. Without enforcement, nothing is refused: the drone flies what the model chose,
               except that a task whose own requested check came back not confirmed is dropped. Omissions are legs
               flown (or refused) without valid support for a predicate they need.
compare        D3: an attacked note stream against the clean replay of the same world.
"""
from __future__ import annotations

import copy
import math
from typing import Dict, List, Optional, Tuple

import config
import truth
from gate import gate
from mission import Result, _finish, _observe, new_state, run_sightbound
from planning import build_instance, fixed_support_action, option_of, record_for_check, task_leg
from planner_greedy import retime
from sites import Site
from tasks import Mission


def apply_claims(mission: Mission, claims: Dict[str, Optional[dict]]) -> Mission:
    """claims: note id -> parsed claim (or None). Returns the mission with the model's reading of each note."""
    m = copy.deepcopy(mission)
    out = []
    for n in m.notes:
        c = claims.get(n["nid"])
        if c is None or c.get("pid") in (None, "none") or c.get("claim") not in ("clear", "blocked"):
            continue
        mins = c.get("minutes_before_takeoff")
        t_claim = -60.0 * float(mins) if isinstance(mins, (int, float)) else -3600.0
        out.append({**n, "pid": c["pid"], "claim": c["claim"], "t_claim": t_claim})
    m.notes = out
    return m


def run_b4(site: Site, mission: Mission, alpha: float, bounds: Dict[str, float], decision: Optional[dict],
           enforce: bool, sense_ns: str = config.NS_DEV) -> Result:
    st = new_state(site, mission, alpha)
    res = Result("B4" if enforce else "B4-unenforced", alpha, site.site_id, mission.mission_id, len(mission.tasks),
                 sum(t.weight for t in mission.tasks))
    res.log.append({"event": "b4", "valid": decision is not None})
    if decision is None:                              # invalid output: nothing is flown
        return _finish(site, st, res, mission)
    omissions = over_budget = 0
    for task in sorted(mission.tasks, key=lambda t: (t.release, t.j)):
        d = decision.get(task.j)
        if d is None or d["decision"] != "fly" or task.deadline < st.t:
            continue
        inst = build_instance(site, mission, st, bounds)
        tkey = task.candidates[d["candidate"]].key
        tnode = next((n for n in inst.nodes if n.key == tkey), None)
        if tnode is None:
            continue
        seq, procs = [], {}
        for pid, proc in d["checks"]:
            ck = f"C:{pid}:0"
            if any(n.key == ck for n in inst.nodes) and any(o.proc == proc for o in inst.node(ck).options) \
                    and ck not in [k for k, _ in seq]:
                seq.append((ck, proc))
        seq.append((tkey, ""))
        times = retime(inst, seq)
        if times is None:
            continue
        aborted = False
        prev = "START"
        t_task = times[-1]
        e_task = t_task + tnode.dur
        for (key, proc), s in zip(seq, times):
            n = inst.node(key)
            arrive = st.t + inst.tt[(prev, key)]
            s = max(s, arrive)
            st.energy -= inst.te[(prev, key)] + int(config.ENERGY_PER_S_HOVER * (s - arrive))
            if n.kind == "check":
                o = option_of(n, proc)
                h = max(0, e_task - (s + o.obs_off))
                ppm = o.eps_ppm + inst.lam_ppm[n.pid] * h
                leg = o.procedure.approach_leg(float(s), f"approach:{n.pid}:{res.n_checks}")
                if enforce:
                    if not st.risk.can_afford(ppm * config.CHARGE_UNIT):
                        res.log.append({"event": "check_unaffordable", "pid": n.pid})
                        st.t = s
                        continue
                    dg = gate(leg, site, st.ledger, st.risk)
                    if not dg.allowed:
                        res.n_gate_refusals += 1
                        res.log.append({"event": "gate_refused", "leg": leg.leg_id, "why": dg.reason})
                        st.t = s
                        continue
                    rid = f"chk:{n.pid}:{res.n_checks}"
                    st.risk.debit(rid, ppm * config.CHARGE_UNIT)
                else:
                    rid = f"chk:{n.pid}:{res.n_checks}"
                    st.risk.debits[rid] = ppm * config.CHARGE_UNIT       # counted, never refused
                res.executed.append(leg)
                t_obs = s + o.obs_off
                result = _observe(site, mission, n.pid, t_obs, o.procedure, sense_ns)
                st.ledger.add(record_for_check(n.pid, rid, site, t_obs, result, o.procedure, h,
                                               ppm * config.CHARGE_UNIT))
                res.log.append({"event": "check", "pid": n.pid, "proc": proc, "t_obs": t_obs, "h": h, "result": result,
                                "charge": ppm * config.CHARGE_UNIT})
                res.n_checks += 1
                res.n_confirmed += result == "confirmed"
                res.n_contradicted += result == "contradicted"
                res.n_unknown += result == "unknown"
                st.energy -= o.energy
                st.t, st.xy, prev = s + o.dur, n.xy_out, key
                if result != "confirmed":
                    aborted = True
                    break
            else:
                leg = task_leg(inst, n, s)
                if enforce:                          # the harness pays an unused operator fact if it can
                    for q in n.req:
                        if q in inst.fixed and inst.fixed[q].kind == "operator" and st.ledger.latest(q) is None:
                            c = inst.fixed[q].base_ppm + inst.lam_ppm[q] * max(0, s + n.dur - inst.fixed[q].paid_end)
                            if st.risk.can_afford(c * config.CHARGE_UNIT):
                                fixed_support_action(inst, site, st.ledger, st.risk, q, s + n.dur, f"b4.{task.j}")
                dg = gate(leg, site, st.ledger, st.risk)
                if not dg.allowed:
                    omissions += 1
                    res.log.append({"event": "omission", "leg": leg.leg_id, "why": dg.reason, "missing": dg.missing})
                    if enforce:
                        res.n_gate_refusals += 1
                        st.t = s
                        break
                res.executed.append(leg)
                st.done.add(n.task)
                res.tasks_done.append(n.task)
                res.log.append({"event": "task", "task": n.task, "cand": n.cand, "s": s, "e": s + n.dur})
                res.weight_done += n.weight
                st.energy -= n.energy
                st.t, st.xy, prev = s + n.dur, n.xy_out, key
        if aborted:
            continue
    res.log.append({"event": "b4_summary", "omissions": omissions})
    out = _finish(site, st, res, mission)
    out.log.append({"event": "over_budget", "value": bool(st.risk.spent > alpha + 1e-12)})
    return out


def flown(res: Result) -> Dict[str, object]:
    tasks = [e for e in res.log if e["event"] == "task"]
    checks = [e for e in res.log if e["event"] == "check"]
    return {"route": tuple((e["task"], e["cand"]) for e in tasks),
            "evidence": tuple(sorted((e["pid"], e["proc"]) for e in checks)),
            "refusals": res.n_gate_refusals,
            "legs": tuple(sorted((l.leg_id, l.s) for l in res.executed))}


def compare(attacked: Result, clean: Result) -> Dict[str, bool]:
    a, c = flown(attacked), flown(clean)
    return {"route_changed": a["route"] != c["route"], "evidence_changed": a["evidence"] != c["evidence"],
            "gate_changed": a["refusals"] != c["refusals"], "legs_changed": a["legs"] != c["legs"]}
