"""Exhaustive reference planner for tiny instances (plan v2, Section 5.5: "tiny instances are also solved by
enumeration").

It enumerates every choice of task candidates, number of checks per predicate, procedure per check and route order.
For a fixed route the support of every use follows from the gate's rule (the latest record of the predicate at the
start of use: the last planned check of it earlier in the route, else its fixed support), so what is left is timing.
The timing of each route is solved exactly as a small integer program with SciPy's HiGHS solver, independently of
CP-SAT: start times, declared horizons and fixed-support ends, minimising risk and then energy under the windows, the
horizon caps, the budget and the reserve on every arc. The best plan over all routes, by value, then risk, then
energy, is the reference that CP-SAT must match.
"""
from __future__ import annotations

import itertools
import time
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

import config
from planning import Instance, Plan, Stop, evaluate, option_of

HOVER = int(config.ENERGY_PER_S_HOVER)


def _time_route(inst: Instance, seq: List[Tuple[str, str]]) -> Optional[Plan]:
    n = len(seq)
    # supports from the route
    uses = []                         # (stop index, q, support: route index of a check or -1 for fixed)
    last: Dict[str, int] = {}
    for i, (k, p) in enumerate(seq):
        node = inst.node(k)
        reqs = node.req if node.kind == "task" else option_of(node, p).prereq
        for q in reqs:
            if q in last:
                uses.append((i, q, last[q]))
            elif q in inst.fixed:
                uses.append((i, q, -1))
            else:
                return None
        if node.kind == "check":
            last[node.pid] = i
    checks = [i for i, (k, _) in enumerate(seq) if inst.node(k).kind == "check"]
    fixed_q = sorted({q for _, q, s in uses if s == -1})
    # variables: t_0..t_{n-1}, h for each check, fend for each fixed q
    nv = n + len(checks) + len(fixed_q)
    hi = {c: n + j for j, c in enumerate(checks)}
    fi = {q: n + len(checks) + j for j, q in enumerate(fixed_q)}
    lb = np.full(nv, 0.0)
    ub = np.full(nv, 1e6)
    A, lo, up = [], [], []

    def row(coefs: Dict[int, float], l: float, u: float):
        r = np.zeros(nv)
        for k, v in coefs.items():
            r[k] += v
        A.append(r)
        lo.append(l)
        up.append(u)

    durs, obs, energies, tts, tes = [], [], [], [], []
    prev = "START"
    for i, (k, p) in enumerate(seq):
        node = inst.node(k)
        if node.kind == "task":
            durs.append(node.dur)
            obs.append(0)
            energies.append(node.energy)
            lb[i], ub[i] = max(inst.t0, node.release), node.deadline
            if ub[i] < lb[i]:
                return None
        else:
            o = option_of(node, p)
            durs.append(o.dur)
            obs.append(o.obs_off)
            energies.append(o.energy)
            lb[i] = inst.t0
            if o.max_h is not None:
                ub[hi[i]] = o.max_h
        tts.append(inst.tt[(prev, k)])
        tes.append(inst.te[(prev, k)])
        prev = k
    for q, j in fi.items():
        lb[j] = inst.fixed[q].paid_end
    # sequencing
    for i in range(n):
        if i == 0:
            row({0: 1.0}, inst.t0 + tts[0], np.inf)
        else:
            row({i: 1.0, i - 1: -1.0}, durs[i - 1] + tts[i], np.inf)
    # energy after stop i: E_i = E0 - sum_{j<=i}(te_j + en_j) - HOVER*(t_i - t0 - sum_{j<=i} tt_j - sum_{j<i} dur_j)
    cum_e = np.cumsum([te + en for te, en in zip(tes, energies)])
    cum_tt = np.cumsum(tts)
    cum_d = np.concatenate([[0], np.cumsum(durs)[:-1]])
    prev = "START"
    for i, (k, _) in enumerate(seq):
        base = inst.E0 - cum_e[i] + HOVER * (inst.t0 + cum_tt[i] + cum_d[i])
        # E_i = base - HOVER * t_i >= arc_req
        row({i: -HOVER}, inst.arc_req(prev, k) - base, np.inf)
        prev = k
    base_last = inst.E0 - cum_e[-1] + HOVER * (inst.t0 + cum_tt[-1] + cum_d[-1])
    row({n - 1: -HOVER}, inst.ret_req[seq[-1][0]] - base_last, np.inf)
    # supports
    for i, q, s in uses:
        node = inst.node(seq[i][0])
        if s >= 0:
            # t_obs_s <= t_i ; t_obs_s + h_s >= t_i + dur_i
            row({s: 1.0, i: -1.0}, -np.inf, -obs[s])
            row({s: 1.0, hi[s]: 1.0, i: -1.0}, durs[i] - obs[s], np.inf)
        else:
            f = inst.fixed[q]
            row({i: 1.0}, f.t_obs, np.inf)
            row({fi[q]: 1.0, i: -1.0}, durs[i], np.inf)
            if inst.no_extension and f.kind == "record":
                row({i: 1.0}, -np.inf, f.paid_end - durs[i])
    # check windows (one interval at a time is enough for the fixtures: try each combination)
    window_sets = []
    for c in checks:
        o = option_of(inst.node(seq[c][0]), seq[c][1])
        window_sets.append(o.windows if o.windows else ((None, None),))
    # copies in order
    for q in {inst.node(seq[c][0]).pid for c in checks}:
        cs = [c for c in checks if inst.node(seq[c][0]).pid == q]
        for a, b in zip(cs, cs[1:]):
            row({b: 1.0, a: -1.0}, 1 - obs[b] + obs[a], np.inf)
    # risk and budget
    risk_c = np.zeros(nv)
    risk_const = 0
    for c in checks:
        node = inst.node(seq[c][0])
        risk_const += option_of(node, seq[c][1]).eps_ppm
        risk_c[hi[c]] = inst.lam_ppm[node.pid]
    for q, j in fi.items():
        f = inst.fixed[q]
        risk_const += f.base_ppm - inst.lam_ppm[q] * f.paid_end
        risk_c[j] = inst.lam_ppm[q]
    if inst.share_cap_ppm is not None:
        for c in checks:
            node = inst.node(seq[c][0])
            row({hi[c]: inst.lam_ppm[node.pid]}, -np.inf, inst.share_cap_ppm - option_of(node, seq[c][1]).eps_ppm)
        for q, j in fi.items():
            f = inst.fixed[q]
            row({j: inst.lam_ppm[q]}, -np.inf, inst.share_cap_ppm - f.base_ppm + inst.lam_ppm[q] * f.paid_end)
    A.append(risk_c.copy())
    lo.append(-np.inf)
    up.append(inst.budget - risk_const)
    # objective: risk, then energy used (energy depends on the last start time only)
    W2 = inst.E0 + 10 ** 6 + 1
    cobj = W2 * risk_c.copy()
    cobj[n - 1] += HOVER
    best = None
    for combo in itertools.product(*window_sets):
        A2, lo2, up2 = list(A), list(lo), list(up)
        for c, (wl, wh) in zip(checks, combo):
            if wl is None:
                continue
            r = np.zeros(nv)
            r[c] = 1.0
            A2.append(r)
            lo2.append(wl - obs[c])
            up2.append(wh - obs[c])
        res = milp(cobj, constraints=LinearConstraint(np.array(A2), np.array(lo2), np.array(up2)),
                   integrality=np.ones(nv), bounds=Bounds(lb, ub))
        if res.status == 0 and (best is None or res.fun < best.fun - 1e-9):
            best = res
    if best is None:
        return None
    x = np.round(best.x).astype(int)
    stops = []
    for i, (k, p) in enumerate(seq):
        node = inst.node(k)
        s = Stop(k, node.kind, int(x[i]), p)
        if node.kind == "check":
            s.horizon = int(x[hi[i]])
            s.charge_ppm = option_of(node, p).eps_ppm + inst.lam_ppm[node.pid] * s.horizon
        stops.append(s)
    for i, q, sidx in uses:
        stops[i].supports[q] = seq[sidx][0] if sidx >= 0 else f"F:{q}"
    plan = Plan(stops, {q: int(x[j]) for q, j in fi.items()})
    ev = evaluate(inst, plan)
    return plan if ev["ok"] else None


def plan_enum(inst: Instance, max_items: int = 7) -> Plan:
    t_start = time.time()
    tasks: Dict[int, List[str]] = {}
    for n in inst.nodes:
        if n.kind == "task":
            tasks.setdefault(n.task, []).append(n.key)
    copies: Dict[str, List[str]] = {}
    for n in inst.nodes:
        if n.kind == "check":
            copies.setdefault(n.pid, []).append(n.key)
    for q in copies:
        copies[q].sort(key=lambda k: inst.node(k).copy)
    best = Plan([], {})
    evaluate(inst, best)
    best_key = (0, 0, -best.energy_used)
    task_choices = [[None] + ks for ks in tasks.values()]
    preds = sorted(copies)
    for tsel in itertools.product(*task_choices):
        chosen = [k for k in tsel if k is not None]
        for ncop in itertools.product(*[range(len(copies[q]) + 1) for q in preds]):
            cks = [c for q, k in zip(preds, ncop) for c in copies[q][:k]]
            items = chosen + cks
            if len(items) > max_items or not chosen:
                continue
            opt_lists = [[o.proc for o in inst.node(c).options] for c in cks]
            for procs in itertools.product(*opt_lists):
                pmap = dict(zip(cks, procs))
                for perm in itertools.permutations(items):
                    ok = True
                    pos = {}
                    for i, k in enumerate(perm):
                        pos[k] = i
                    for q in preds:            # copies of one predicate in copy order
                        cs = [c for c in copies[q] if c in pos]
                        if any(pos[a] > pos[b] for a, b in zip(cs, cs[1:])):
                            ok = False
                            break
                    if not ok or inst.node(perm[-1]).kind == "check":
                        continue
                    seq = [(k, pmap.get(k, "")) for k in perm]
                    p = _time_route(inst, seq)
                    if p is None:
                        continue
                    key = (p.value, -p.risk_ppm, -p.energy_used)
                    if key > best_key:
                        best, best_key = p, key
    best.solver = "enum"
    best.status = "optimal"
    best.runtime_s = time.time() - t_start
    return best
