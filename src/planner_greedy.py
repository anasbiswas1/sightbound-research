"""Greedy evidence planner (plan v2, Section 5.5; amendment 1).

The greedy planner builds the same kind of plan as the exact one, in four steps:

1. Tasks. Start from every remaining task with its best-valued candidate leg, in order of release time.
2. Checks. For each predicate, the uses (task legs and check approaches) in route order are split into at most one
   prefix served by a fixed support (an existing record or an operator fact) and at most CHECK_COPIES groups, each
   served by one new check flown just before the group's first use. The split with the smallest risk is taken
   (energy breaks ties). Because a group is contiguous in route order and its check comes just before its first use,
   the latest record at every use is the one assigned to it, as the gate requires.
3. Repair. If the plan breaks a window, the budget or the reserve, drop the task whose removal keeps the most value
   (trying every task), and repeat; then try substitutes and re-adding dropped tasks in order of value.
4. Optional energy moves (off by default, amendment 2): while budget is left, merge two checks of one predicate or
   switch a check to a cheaper-energy procedure, taking the move with the most energy saved per unit of risk added.
   The planner's objective is value, then risk, then energy: it never spends safety budget to save battery, because
   budget left unspent pays for rechecks and substitutes when a check comes back contradicted.

Times are set by a forward pass (earliest start, waiting for releases) and a backward pass that slides every check as
late as it can go without delaying the next stop, so horizons are as short as the route allows.
"""
from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

import config
from planning import Instance, Node, Plan, Stop, evaluate, fixed_charge_ppm, option_of

Seq = List[Tuple[str, str]]           # (node key, procedure or "")


def _dur(inst: Instance, key: str, proc: str) -> int:
    n = inst.node(key)
    return option_of(n, proc).dur if n.kind == "check" else n.dur


def retime(inst: Instance, seq: Seq, late: bool = False) -> Optional[List[int]]:
    """Earliest start for every stop (waiting for releases), then every check slid as late as it can go without
    delaying the next stop. With late=True every stop but the last is slid that way (tasks within their windows), so
    uses of one predicate move closer together and one check can serve more of them."""
    t, prev, out = inst.t0, "START", []
    for key, proc in seq:
        n = inst.node(key)
        s = t + inst.tt[(prev, key)]
        if n.kind == "task":
            s = max(s, n.release)
            if s > n.deadline:
                return None
        else:
            o = option_of(n, proc)
            if o.windows:
                ok = False
                for lo, hi in sorted(o.windows):
                    if s + o.obs_off <= hi:
                        s = max(s, lo - o.obs_off)
                        ok = True
                        break
                if not ok:
                    return None
        out.append(s)
        t, prev = s + _dur(inst, key, proc), key
    for i in range(len(seq) - 2, -1, -1):
        key, proc = seq[i]
        n = inst.node(key)
        if n.kind != "check" and not late:
            continue
        nxt = seq[i + 1][0]
        latest = out[i + 1] - inst.tt[(key, nxt)] - _dur(inst, key, proc)
        if n.kind == "task":
            latest = min(latest, n.deadline)
        else:
            o = option_of(n, proc)
            if o.windows:
                ws = [hi - o.obs_off for lo, hi in o.windows if lo - o.obs_off <= latest]
                latest = min(latest, max(ws)) if ws else out[i]
        if latest > out[i]:
            out[i] = latest
    return out


def _uses(inst: Instance, seq: Seq, times: List[int]) -> Dict[str, List[Tuple[int, int, int]]]:
    """pid -> [(route index, start, end)] for every use in route order."""
    out: Dict[str, List[Tuple[int, int, int]]] = {}
    for i, (key, proc) in enumerate(seq):
        n = inst.node(key)
        if n.kind == "task":
            for q in n.req:
                out.setdefault(q, []).append((i, times[i], times[i] + n.dur))
        else:
            o = option_of(n, proc)
            for q in o.prereq:
                out.setdefault(q, []).append((i, times[i], times[i] + o.dur))
    return out


def assemble(inst: Instance, seq: Seq, times: List[int]) -> Plan:
    """Supports follow from the sequence: each use is served by the latest check of its predicate before it in the
    route, or by the fixed support if no new check comes before it. Horizons are the shortest that cover the uses."""
    stops = [Stop(k, inst.node(k).kind, times[i], p) for i, (k, p) in enumerate(seq)]
    last_check: Dict[str, int] = {}
    fixed_end: Dict[str, int] = {}
    need_h: Dict[int, int] = {}
    for i, (key, proc) in enumerate(seq):
        n = inst.node(key)
        if n.kind == "task":
            reqs, end = n.req, times[i] + n.dur
        else:
            o = option_of(n, proc)
            reqs, end = o.prereq, times[i] + o.dur
        for q in reqs:
            if q in last_check:
                j = last_check[q]
                stops[i].supports[q] = seq[j][0]
                tob = times[j] + option_of(inst.node(seq[j][0]), seq[j][1]).obs_off
                need_h[j] = max(need_h.get(j, 0), end - tob)
            else:
                stops[i].supports[q] = f"F:{q}"
                fixed_end[q] = max(fixed_end.get(q, -10 ** 9), end)
        if n.kind == "check":
            last_check[n.pid] = i
    for i, s in enumerate(stops):
        if s.kind == "check":
            n = inst.node(s.key)
            s.horizon = need_h.get(i, 0)
            s.charge_ppm = option_of(n, s.proc).eps_ppm + inst.lam_ppm[n.pid] * s.horizon
    return Plan(stops, fixed_end)


def _risk_of_group(inst: Instance, q: str, eps_ppm: int, t_obs: int, end: int) -> int:
    return eps_ppm + inst.lam_ppm[q] * max(0, end - t_obs)


def _best_proc(inst: Instance, q: str, prefer_energy: bool = False) -> Optional[str]:
    copies = [n for n in inst.nodes if n.kind == "check" and n.pid == q]
    if not copies:
        return None
    opts = copies[0].options
    key = (lambda o: (o.energy, o.eps_ppm)) if prefer_energy else (lambda o: (o.eps_ppm, o.energy))
    return min(opts, key=key).proc


def _check_nodes(inst: Instance, q: str) -> List[str]:
    return [n.key for n in inst.nodes if n.kind == "check" and n.pid == q]


def _place_checks(inst: Instance, tasks_seq: List[str], procs: Dict[str, str], merge: Dict[str, int],
                  late: bool = False) -> Optional[Seq]:
    """Insert checks into a task sequence. merge[q] limits the number of new checks of q (default CHECK_COPIES).
    Repeats until the sequence stops changing, because checks bring their own approach requirements."""
    seq: Seq = [(k, "") for k in tasks_seq]
    for _ in range(5):
        times = retime(inst, seq, late)
        if times is None:
            return None
        uses = _uses(inst, seq, times)
        anchored: Dict[Tuple[str, str], List[Tuple[str, str]]] = {}
        for q in sorted(uses):
            us = uses[q]
            nodes = _check_nodes(inst, q)
            proc = (procs.get(q) or _best_proc(inst, q)) if nodes else None
            fixed = inst.fixed.get(q)
            limit = min(merge.get(q, config.CHECK_COPIES), len(nodes)) if proc else 0
            o = option_of(inst.node(nodes[0]), proc) if proc else None
            best = None
            m = len(us)
            for a in range(m + 1):                          # uses [0, a) rely on the fixed support
                if a > 0 and fixed is None:
                    break
                end_a = max(e for _, _, e in us[:a]) if a > 0 else None
                if a > 0 and inst.no_extension and fixed.kind == "record" and end_a > fixed.paid_end:
                    break
                fr = fixed_charge_ppm(inst, q, end_a) if a > 0 else 0
                if inst.share_cap_ppm is not None and fr > inst.share_cap_ppm:
                    continue
                rest = us[a:]
                if not rest:
                    splits = [[]]
                else:
                    splits = ([[0]] if limit >= 1 else []) + ([[0, b] for b in range(1, len(rest))] if limit >= 2 else [])
                for sp in splits:
                    risk, ok = fr, True
                    for gi, st in enumerate(sp):
                        en = sp[gi + 1] if gi + 1 < len(sp) else len(rest)
                        grp = rest[st:en]
                        t_obs_est = grp[0][1] - (o.dur - o.obs_off) - 2
                        last = max(e for _, _, e in grp)
                        c = _risk_of_group(inst, q, o.eps_ppm, t_obs_est, last)
                        if (o.max_h is not None and last - t_obs_est > o.max_h) or \
                                (inst.share_cap_ppm is not None and c > inst.share_cap_ppm):
                            ok = False
                        risk += c
                    if ok and (best is None or (risk, len(sp)) < (best[0], len(best[2]))):
                        best = (risk, a, sp)
            if best is None:
                return None
            _, a, sp = best
            rest = us[a:]
            for gi, st in enumerate(sp):
                anchored.setdefault(seq[rest[st][0]], []).append((nodes[gi], proc))
        final: Seq = []
        visiting = set()

        def emit(item):
            if item in visiting:
                return
            visiting.add(item)
            for c in sorted(anchored.get(item, [])):
                emit(c)
            final.append(item)

        for item in seq:
            if inst.node(item[0]).kind == "task":
                emit(item)
        if final == seq:
            return seq
        seq = final
    return seq


def _build(inst: Instance, tasks_seq: List[str], procs: Dict[str, str], merge: Dict[str, int]) -> Optional[Plan]:
    """Place checks on the early and on the late schedule, time each resulting route both ways, and keep one checked
    plan. inst.meta["schedule"] chooses which (amendment 9):
    - "risk" (the rule before amendment 9, and the default for an instance that does not say): lowest risk, then energy.
    - "recourse": a plan timed on the early schedule (every task at its earliest start) when one is feasible and its
      risk is within inst.meta["headroom"] (default 1: any feasible one) of the budget the lowest-risk plan leaves;
      lowest risk, then energy, among those. Otherwise the lowest-risk plan. Every task then ends as early as the
      route allows, which leaves the most time to act on a check that comes back contradicted."""
    mode = inst.meta.get("schedule", "risk")
    headroom = float(inst.meta.get("headroom", 1.0))
    feasible, last = [], None
    seqs = []
    for late in (False, True):
        seq = _place_checks(inst, tasks_seq, procs, merge, late)
        if seq is not None and seq not in seqs:
            seqs.append(seq)
    for seq in seqs:
        for late in (False, True):
            times = retime(inst, seq, late)
            if times is None:
                continue
            plan = assemble(inst, seq, times)
            ev = evaluate(inst, plan)
            if not ev["ok"]:
                plan.meta["why"] = ev["why"]
                plan.status = "infeasible"
                last = plan
                continue
            feasible.append((plan, not late))
    if not feasible:
        return last
    best = None
    for plan, _ in feasible:                                   # lowest risk, then energy (first found wins a tie)
        if best is None or (-plan.risk_ppm, -plan.energy_used) > (-best.risk_ppm, -best.energy_used):
            best = plan
    if mode == "recourse":
        cap = best.risk_ppm + headroom * max(0, inst.budget - best.risk_ppm)
        early = None
        for plan, is_early in feasible:
            if is_early and plan.risk_ppm <= cap + 1e-9 and (
                    early is None or (-plan.risk_ppm, -plan.energy_used) > (-early.risk_ppm, -early.energy_used)):
                early = plan
        if early is not None:
            early.meta["schedule"] = "early"
            return early
    return best


def _order(inst: Instance, keys: List[str]) -> List[str]:
    return sorted(keys, key=lambda k: (inst.node(k).release, inst.node(k).task))


def plan_greedy(inst: Instance, time_limit_s: float = 5.0, energy_moves: bool = False) -> Plan:
    t_start = time.time()
    by_task: Dict[int, List[Node]] = {}
    for n in inst.nodes:
        if n.kind == "task":
            by_task.setdefault(n.task, []).append(n)
    for j in by_task:
        by_task[j].sort(key=lambda n: (-n.value, n.cand))
    choice = {j: by_task[j][0].key for j in by_task if by_task[j][0].value > 0}
    procs: Dict[str, str] = {}
    merge: Dict[str, int] = {}

    def build(ch: Dict[int, str]) -> Optional[Plan]:
        return _build(inst, _order(inst, list(ch.values())), procs, merge)

    def ok(p: Optional[Plan]) -> bool:
        return p is not None and p.status != "infeasible"

    plan = build(choice)
    dropped: List[int] = []
    while not ok(plan) and choice:
        best = None
        for j in list(choice):
            trial = dict(choice)
            del trial[j]
            p = build(trial)
            score = (ok(p), sum(inst.node(k).value for k in trial.values()), -(p.risk_ppm if ok(p) else 0),
                     -(p.energy_used if ok(p) else 0))
            if best is None or score > best[0]:
                best = (score, j, p)
        if best is None:
            break
        _, j, plan = best
        del choice[j]
        dropped.append(j)
        if time.time() - t_start > time_limit_s:
            break
    if not ok(plan):
        plan = build({})
    # substitutes and re-adding, by value
    for j in sorted(by_task, key=lambda j: -max(n.value for n in by_task[j])):
        if time.time() - t_start > time_limit_s:
            break
        for n in by_task[j]:
            if n.value <= 0 or choice.get(j) == n.key:
                continue
            trial = dict(choice)
            trial[j] = n.key
            p = build(trial)
            if ok(p) and (p.value, -p.risk_ppm, -p.energy_used) > (plan.value, -plan.risk_ppm, -plan.energy_used):
                choice, plan = trial, p
    # energy moves: merge checks (fewer copies) or cheaper procedures while the budget allows
    improved = energy_moves
    while improved and time.time() - t_start <= time_limit_s:
        improved = False
        best = None
        preds = sorted({inst.node(s.key).pid for s in plan.stops if s.kind == "check"})
        for q in preds:
            moves = []
            cur = sum(1 for s in plan.stops if s.kind == "check" and inst.node(s.key).pid == q)
            if cur > 1:
                moves.append(("merge", q, cur - 1))
            for o in inst.node(_check_nodes(inst, q)[0]).options:
                if o.proc != (procs.get(q) or _best_proc(inst, q)):
                    moves.append(("proc", q, o.proc))
            for mv in moves:
                pr, mg = dict(procs), dict(merge)
                if mv[0] == "merge":
                    mg[q] = mv[2]
                else:
                    pr[q] = mv[2]
                p = _build(inst, _order(inst, list(choice.values())), pr, mg)
                if not ok(p) or p.value < plan.value or p.energy_used >= plan.energy_used:
                    continue
                gain = plan.energy_used - p.energy_used
                extra = max(1, p.risk_ppm - plan.risk_ppm)
                if best is None or gain / extra > best[0]:
                    best = (gain / extra, pr, mg, p)
        if best is not None:
            _, procs, merge, plan = best
            improved = True
    plan.solver = "greedy"
    plan.runtime_s = time.time() - t_start
    if plan.status != "infeasible":
        plan.status = "feasible"
    return plan
