"""Exact evidence planner with OR-Tools CP-SAT (plan v2, Section 5.5, Eqs. 7 to 10).

One optional node per task candidate and per (predicate, copy) check; a circuit through the launch point orders the
selected nodes. Each check chooses one procedure and a declared horizon; each use (task leg or check approach) chooses
exactly one support for each predicate it needs: a selected check of that predicate taken before the use starts and
lasting past its end, or the predicate's fixed support. The chosen support must be the latest record at the start of
use, as the gate requires: any later planned check of the same predicate must come after the use starts. Charges are
integers (ppm), the budget is rounded down, and every arc keeps the energy reserve at its worst point.

Objective, lexicographic: planning value kept, then risk spent, then energy used (amendment 2). Returned plans are labelled
"optimal" (proven), "feasible" (time limit reached with a solution) or "unknown" (no solution found in time).
"""
from __future__ import annotations

import time
from typing import Dict, List

from ortools.sat.python import cp_model

import config
from planning import Instance, Plan, Stop, evaluate


def _shrink(inst: Instance, stops, fixed_end):
    """Declare the shortest horizons that still cover every assigned use (never raises a charge)."""
    from planning import option_of
    need, fneed, tob = {}, {}, {}
    for s in stops:
        if s.kind == "check":
            tob[s.key] = s.t + option_of(inst.node(s.key), s.proc).obs_off
    for s in stops:
        n = inst.node(s.key)
        e = s.t + (option_of(n, s.proc).dur if n.kind == "check" else n.dur)
        for q, sup in s.supports.items():
            if sup.startswith("F:"):
                fneed[q] = max(fneed.get(q, -10 ** 9), e)
            else:
                need[sup] = max(need.get(sup, 0), e - tob[sup])
    for s in stops:
        if s.kind == "check":
            n = inst.node(s.key)
            s.horizon = min(s.horizon, max(0, need.get(s.key, 0)))
            s.charge_ppm = option_of(n, s.proc).eps_ppm + inst.lam_ppm[n.pid] * s.horizon
    for q in list(fixed_end):
        fixed_end[q] = max(inst.fixed[q].paid_end, min(fixed_end[q], fneed.get(q, inst.fixed[q].paid_end)))


def plan_cpsat(inst: Instance, time_limit_s: float = config.CPSAT_TIME_LIMIT_S, workers: int = config.CPSAT_WORKERS,
               hint: Plan = None, log: bool = False) -> Plan:
    t_start = time.time()
    m = cp_model.CpModel()
    nodes = inst.nodes
    N = len(nodes)
    idx = {n.key: i + 1 for i, n in enumerate(nodes)}
    T_MAX = inst.t0 + 8000
    E0 = inst.E0
    sel = {n.key: m.NewBoolVar(f"sel[{n.key}]") for n in nodes}
    t = {}
    for n in nodes:
        if n.kind == "task":
            t[n.key] = m.NewIntVar(max(inst.t0, n.release), max(n.deadline, inst.t0), f"t[{n.key}]")
        else:
            t[n.key] = m.NewIntVar(inst.t0, T_MAX, f"t[{n.key}]")
    E = {n.key: m.NewIntVar(0, E0, f"E[{n.key}]") for n in nodes}
    E_final = m.NewIntVar(-10 ** 6, E0, "E_final")
    ob, dur, serv, tobs, h, charge = {}, {}, {}, {}, {}, {}
    for n in nodes:
        if n.kind == "task":
            dur[n.key] = n.dur
            serv[n.key] = n.energy
            continue
        ob[n.key] = [m.NewBoolVar(f"ob[{n.key},{o.proc}]") for o in n.options]
        m.Add(sum(ob[n.key]) == sel[n.key])
        dur[n.key] = sum(b * o.dur for b, o in zip(ob[n.key], n.options))
        serv[n.key] = sum(b * o.energy for b, o in zip(ob[n.key], n.options))
        tobs[n.key] = m.NewIntVar(inst.t0, T_MAX + 200, f"tobs[{n.key}]")
        m.Add(tobs[n.key] == t[n.key] + sum(b * o.obs_off for b, o in zip(ob[n.key], n.options)))
        hmax = 8000
        h[n.key] = m.NewIntVar(0, hmax, f"h[{n.key}]")
        m.Add(h[n.key] == 0).OnlyEnforceIf(sel[n.key].Not())
        for b, o in zip(ob[n.key], n.options):
            if o.max_h is not None:
                m.Add(h[n.key] <= o.max_h).OnlyEnforceIf(b)
            if o.windows:
                dom = cp_model.Domain.FromIntervals([[lo, hi] for lo, hi in o.windows])
                w = m.NewIntVarFromDomain(dom, f"w[{n.key},{o.proc}]")
                m.Add(tobs[n.key] == w).OnlyEnforceIf(b)
        charge[n.key] = m.NewIntVar(0, 10 ** 7, f"charge[{n.key}]")
        m.Add(charge[n.key] == sum(b * o.eps_ppm for b, o in zip(ob[n.key], n.options))
              + inst.lam_ppm[n.pid] * h[n.key])
        if inst.share_cap_ppm is not None:
            m.Add(charge[n.key] <= inst.share_cap_ppm)
    end = {n.key: t[n.key] + dur[n.key] for n in nodes}
    # one candidate per task
    by_task: Dict[int, List[str]] = {}
    for n in nodes:
        if n.kind == "task":
            by_task.setdefault(n.task, []).append(n.key)
    for ks in by_task.values():
        m.Add(sum(sel[k] for k in ks) <= 1)
    # copies of a predicate in order
    copies: Dict[str, List[str]] = {}
    for n in nodes:
        if n.kind == "check":
            copies.setdefault(n.pid, []).append(n.key)
    for q, ks in copies.items():
        ks.sort(key=lambda k: inst.node(k).copy)
        for a, b in zip(ks, ks[1:]):
            m.AddImplication(sel[b], sel[a])
            m.Add(tobs[b] >= tobs[a] + 1).OnlyEnforceIf([sel[a], sel[b]])
    # circuit
    arcs = []
    lit = {}
    empty = m.NewBoolVar("empty")
    arcs.append((0, 0, empty))
    for n in nodes:
        v = n.key
        arcs.append((idx[v], idx[v], sel[v].Not()))
        a = m.NewBoolVar(f"arc[S,{v}]")
        arcs.append((0, idx[v], a))
        lit[("START", v)] = a
        b = m.NewBoolVar(f"arc[{v},S]")
        arcs.append((idx[v], 0, b))
        lit[(v, "END")] = b
        for u in nodes:
            if u.key == v:
                continue
            c = m.NewBoolVar(f"arc[{u.key},{v}]")
            arcs.append((idx[u.key], idx[v], c))
            lit[(u.key, v)] = c
    m.AddCircuit(arcs)
    m.Add(E_final == E0 - inst.ret_e["START"]).OnlyEnforceIf(empty)
    for n in nodes:
        v = n.key
        a = lit[("START", v)]
        tt, te = inst.tt[("START", v)], inst.te[("START", v)]
        m.Add(t[v] >= inst.t0 + tt).OnlyEnforceIf(a)
        m.Add(E[v] == E0 - te - int(config.ENERGY_PER_S_HOVER) * (t[v] - inst.t0 - tt) - serv[v]).OnlyEnforceIf(a)
        m.Add(E[v] >= inst.arc_req("START", v)).OnlyEnforceIf(a)
        b = lit[(v, "END")]
        m.Add(E[v] >= inst.ret_req[v]).OnlyEnforceIf(b)
        m.Add(E_final == E[v] - inst.ret_e[v]).OnlyEnforceIf(b)
        for u in nodes:
            if u.key == v:
                continue
            c = lit[(u.key, v)]
            tt, te = inst.tt[(u.key, v)], inst.te[(u.key, v)]
            m.Add(t[v] >= end[u.key] + tt).OnlyEnforceIf(c)
            m.Add(E[v] == E[u.key] - te - int(config.ENERGY_PER_S_HOVER) * (t[v] - end[u.key] - tt)
                  - serv[v]).OnlyEnforceIf(c)
            m.Add(E[v] >= inst.arc_req(u.key, v)).OnlyEnforceIf(c)
    # supports
    fend, fused = {}, {}
    for q, f in inst.fixed.items():
        fend[q] = m.NewIntVar(f.paid_end, T_MAX + 9000, f"fend[{q}]")
        fused[q] = m.NewBoolVar(f"fused[{q}]")
    zF: Dict[str, List] = {q: [] for q in inst.fixed}
    z = {}

    def need(use_key: str, q: str, active):
        """active: literal sum that is 1 when the use needs q."""
        choices = []
        u_start, u_end = t[use_key], end[use_key]
        for c in copies.get(q, []):
            zz = m.NewBoolVar(f"z[{use_key},{q},{c}]")
            z[(use_key, q, c)] = zz
            choices.append(zz)
            m.AddImplication(zz, sel[c])
            m.Add(tobs[c] <= u_start).OnlyEnforceIf(zz)
            m.Add(tobs[c] + h[c] >= u_end).OnlyEnforceIf(zz)
            for c2 in copies[q]:
                if inst.node(c2).copy > inst.node(c).copy:
                    m.Add(tobs[c2] >= u_start + 1).OnlyEnforceIf([zz, sel[c2]])
        if q in inst.fixed:
            f = inst.fixed[q]
            zz = m.NewBoolVar(f"z[{use_key},{q},F]")
            z[(use_key, q, "F")] = zz
            choices.append(zz)
            zF[q].append(zz)
            m.Add(u_start >= f.t_obs).OnlyEnforceIf(zz)
            m.Add(fend[q] >= u_end).OnlyEnforceIf(zz)
            if inst.no_extension and f.kind == "record":
                m.Add(u_end <= f.paid_end).OnlyEnforceIf(zz)
            for c2 in copies.get(q, []):
                m.Add(tobs[c2] >= u_start + 1).OnlyEnforceIf([zz, sel[c2]])
        m.Add(sum(choices) == active)

    for n in nodes:
        if n.kind == "task":
            for q in n.req:
                need(n.key, q, sel[n.key])
        else:
            qs = sorted({q for o in n.options for q in o.prereq})
            for q in qs:
                need(n.key, q, sum(b for b, o in zip(ob[n.key], n.options) if q in o.prereq))
    fcharge = {}
    for q, f in inst.fixed.items():
        if zF[q]:
            m.AddMaxEquality(fused[q], zF[q])
        else:
            m.Add(fused[q] == 0)
        m.Add(fend[q] == f.paid_end).OnlyEnforceIf(fused[q].Not())
        fcharge[q] = m.NewIntVar(0, 10 ** 8, f"fcharge[{q}]")
        m.Add(fcharge[q] == f.base_ppm * fused[q] + inst.lam_ppm[q] * (fend[q] - f.paid_end))
        if inst.share_cap_ppm is not None:
            m.Add(fcharge[q] <= inst.share_cap_ppm)
    risk = sum(charge.values()) + sum(fcharge.values())
    m.Add(risk <= inst.budget)
    value = sum(n.value * sel[n.key] for n in nodes if n.kind == "task")
    W2 = E0 + 10 ** 6 + 1                       # value, then risk, then energy (amendment 2)
    W1 = (inst.budget + 1) * W2
    m.Maximize(W1 * value - W2 * risk - (E0 - E_final))
    if hint is not None and hint.stops and hint.status not in ("infeasible", "invalid"):
        hk = {s.key: s for s in hint.stops}
        route = ["START"] + [s.key for s in hint.stops] + ["END"]
        on = set(zip(route, route[1:]))
        for key, l in lit.items():
            m.AddHint(l, 1 if key in on else 0)
        m.AddHint(empty, 0)
        for n in nodes:
            m.AddHint(sel[n.key], 1 if n.key in hk else 0)
            if n.key in hk:
                s = hk[n.key]
                m.AddHint(t[n.key], s.t)
                if n.kind == "check":
                    for b, o in zip(ob[n.key], n.options):
                        m.AddHint(b, 1 if o.proc == s.proc else 0)
                    m.AddHint(h[n.key], s.horizon)
                for q, sup in s.supports.items():
                    c = "F" if sup.startswith("F:") else sup
                    for (uk, qq, cc), zz in z.items():
                        if uk == n.key and qq == q:
                            m.AddHint(zz, 1 if cc == c else 0)
        for q in inst.fixed:
            used = q in hint.fixed_end
            m.AddHint(fused[q], 1 if used else 0)
            m.AddHint(fend[q], hint.fixed_end[q] if used else inst.fixed[q].paid_end)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(time_limit_s)
    solver.parameters.num_search_workers = int(workers)
    solver.parameters.log_search_progress = bool(log)
    st = solver.Solve(m)
    runtime = time.time() - t_start
    label = {cp_model.OPTIMAL: "optimal", cp_model.FEASIBLE: "feasible"}.get(st, "unknown")
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        p = Plan([], {}, status="unknown" if st == cp_model.UNKNOWN else "infeasible", solver="cpsat",
                 runtime_s=runtime)
        return p
    # read the route
    nxt = {}
    for (u, v), l in lit.items():
        if solver.Value(l):
            nxt[u] = v
    order, cur = [], "START"
    while cur in nxt and nxt[cur] != "END":
        cur = nxt[cur]
        order.append(cur)
    stops = []
    for k in order:
        n = inst.node(k)
        s = Stop(k, n.kind, solver.Value(t[k]))
        if n.kind == "check":
            o = [o for b, o in zip(ob[k], n.options) if solver.Value(b)][0]
            s.proc = o.proc
            s.horizon = solver.Value(h[k])
            s.charge_ppm = solver.Value(charge[k])
            qs = o.prereq
        else:
            qs = n.req
        for q in qs:
            for c in copies.get(q, []) + (["F"] if q in inst.fixed else []):
                if (k, q, c) in z and solver.Value(z[(k, q, c)]):
                    s.supports[q] = c if c != "F" else f"F:{q}"
        stops.append(s)
    fixed_end = {q: solver.Value(fend[q]) for q in inst.fixed if solver.Value(fused[q])}
    _shrink(inst, stops, fixed_end)
    p = Plan(stops, fixed_end, status=label, solver="cpsat", runtime_s=runtime)
    ev = evaluate(inst, p)
    p.meta["objective"] = solver.ObjectiveValue()
    p.meta["bound"] = solver.BestObjectiveBound()
    if not ev["ok"]:
        p.meta["why"] = ev["why"]
        p.status = "invalid"
    return p
