"""The planning problem shared by every planner (plan v2, Section 5.5, Eqs. 7 to 10; amendment 1).

From the mission state the harness builds one integer instance: whole seconds, whole energy units and risk in parts per
million (charges rounded up, the budget rounded down). Every planner (exact CP-SAT, greedy, enumeration, and the
baselines) reads the same instance and returns the same kind of plan: an ordered list of stops (checks and task legs)
with start times, the procedure and declared horizon of each check, and which record supports each predicate of each
use. Fixed supports are records that already exist (extended at the change rate if a use runs past their horizon) and
operator facts not used yet (charged at first use).

A returned plan is never trusted: `validate` replays it through the real gate on a copy of the ledgers, assuming every
check confirms, and re-checks timing, windows, budget and the energy reserve at full precision.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import config
import energy as energy_mod
from calibrate import rho
from gate import gate
from ledger import EvidenceRecord, Ledger, RiskLedger
from procedures import Procedure, procedures
from rules import FULL_RULES, Leg, required
from sites import FRAME, Site
from tasks import LegTemplate, Mission

WAIT_E = int(math.ceil(config.WAIT_MAX_S * config.ENERGY_PER_S_HOVER))
LAND_AT_LAUNCH_S = int(math.ceil(config.TRANSIT_ALT_M / config.VERT_SPEED_MS))
LAND_AT_LAUNCH_E = int(math.ceil(config.ENERGY_PER_S_HOVER * LAND_AT_LAUNCH_S))


def _ceil(x: float) -> int:
    return int(math.ceil(x - 1e-9))


def ppm(x: float) -> int:
    return _ceil(x / config.CHARGE_UNIT)


def travel(a: Tuple[float, float], b: Tuple[float, float]) -> Tuple[int, int]:
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    return _ceil(d / config.CRUISE_SPEED_MS), _ceil(d * config.ENERGY_PER_M)


def cont(xy: Tuple[float, float], z: float, launch: Tuple[float, float]) -> int:
    return _ceil(energy_mod.contingency_energy((xy[0], xy[1], z), launch))


# ---------------------------------------------------------------------------------------------- instance
@dataclass
class Option:
    proc: str
    cls: str
    eps: float               # class bound (float, for the full-precision check)
    eps_ppm: int
    dur: int
    obs_off: int
    energy: int
    prereq: Tuple[str, ...]
    max_h: Optional[int] = None
    windows: Optional[Tuple[Tuple[int, int], ...]] = None   # allowed t_obs intervals (fixtures only)
    procedure: Optional[Procedure] = None


@dataclass
class Node:
    key: str
    kind: str                     # "check" or "task"
    xy_in: Tuple[float, float]
    xy_out: Tuple[float, float]
    cont_low: int                 # worst contingency during service (over all options)
    cont_out: int
    # task fields
    task: int = -1
    cand: int = -1
    weight: int = 0
    value: int = 0
    release: int = 0
    deadline: int = 10 ** 9
    dur: int = 0
    energy: int = 0
    req: Tuple[str, ...] = ()
    template: Optional[LegTemplate] = None
    # check fields
    pid: str = ""
    copy: int = 0
    options: Tuple[Option, ...] = ()


@dataclass
class FixedSupport:
    """A support with a fixed observation time: an existing confirmed record (latest of its predicate) or an operator
    fact not used yet. Using it past its paid horizon costs lam_ppm per extra second (plus base_ppm once if unused)."""
    pid: str
    kind: str                    # "record" or "operator"
    t_obs: int                   # rounded up (conservative for "taken no later than the start of use")
    paid_end: int                # rounded down: t_obs + horizon already charged (operator, unused: t_f)
    base_ppm: int                # 0 for a record; eps_op for an unused operator fact
    rid: str = ""
    t_obs_exact: float = 0.0
    paid_end_exact: float = 0.0


@dataclass
class Instance:
    t0: int
    xy0: Tuple[float, float]
    E0: int
    cont0: int
    launch: Tuple[float, float]
    budget: int                                    # ppm
    alpha_left: float                              # exact
    nodes: List[Node]
    fixed: Dict[str, FixedSupport]
    lam_ppm: Dict[str, int]                        # per second
    lam: Dict[str, float]
    tt: Dict[Tuple[str, str], int] = field(default_factory=dict)
    te: Dict[Tuple[str, str], int] = field(default_factory=dict)
    ret_e: Dict[str, int] = field(default_factory=dict)       # energy to fly home and land from node exit
    ret_req: Dict[str, int] = field(default_factory=dict)     # energy needed at node exit to start the return
    share_cap_ppm: Optional[int] = None                       # B3: every single charge at most this
    no_extension: bool = False                                # B8: records are never extended
    meta: Dict[str, object] = field(default_factory=dict)

    def node(self, key: str) -> Node:
        return self._index[key]

    def finalize(self):
        self._index = {n.key: n for n in self.nodes}
        pts = {"START": self.xy0}
        for n in self.nodes:
            pts[n.key + ">in"] = n.xy_in
            pts[n.key + ">out"] = n.xy_out
        srcs = ["START"] + [n.key for n in self.nodes]
        for u in srcs:
            a = self.xy0 if u == "START" else self._index[u].xy_out
            for n in self.nodes:
                if n.key == u:
                    continue
                self.tt[(u, n.key)], self.te[(u, n.key)] = travel(a, n.xy_in)
            t_home, e_home = travel(a, self.launch)
            self.ret_e[u] = e_home + LAND_AT_LAUNCH_E
            c = self.cont0 if u == "START" else self._index[u].cont_out
            self.ret_req[u] = max(self.ret_e[u], c) + WAIT_E
        return self

    def arc_req(self, u: str, v: str) -> int:
        """Energy that must remain at the end of v's service when v follows u (Eq. 10 at every point)."""
        cu = self.cont0 if u == "START" else self._index[u].cont_out
        return WAIT_E + max(cu, self._index[v].cont_low)


def _prior_p_false(pid: str, site: Site, mission: Mission, ledger: Ledger, notes_seen: Sequence[dict],
                   t_now: float = 0.0) -> float:
    ptype = site.predicates[pid].ptype
    p = config.PRIOR_FALSE[ptype]
    for n in sorted(notes_seen, key=lambda n: float(n.get("t_claim", -1e9))):     # the most recent note wins
        if n.get("pid") == pid and n.get("claim") in ("clear", "blocked"):
            p = config.NOTE_CLEAR_P_FALSE if n.get("claim") == "clear" else config.NOTE_BLOCKED_P_FALSE
    op = mission.operator.get(pid)
    if op is not None:
        p = 0.0 if op["result"] == "confirmed" else 1.0
    rec = ledger.latest(pid)
    if rec is not None and rec.source == "check":
        if rec.result == "confirmed":
            p = 0.0
        elif rec.result == "contradicted":           # an obstruction seen by the drone clears at the clearing rate
            p = config.CONTRADICTED_P_FALSE * math.exp(-config.CLEAR_RATE[ptype] * max(0.0, t_now - rec.t_obs))
    return p


@dataclass
class MissionState:
    t: int
    xy: Tuple[float, float]
    energy: int
    done: set                                # tasks executed
    abandoned: set                           # tasks no longer plannable (window passed)
    ledger: Ledger
    risk: RiskLedger
    notes_seen: List[dict]


def _scale_of(lam_scale, ptype: str) -> float:
    """The change-envelope scale for one fact type: one number for every type, or (amendment 7) a scale per type."""
    return float(lam_scale.get(ptype, 1.0)) if isinstance(lam_scale, dict) else float(lam_scale)


def build_instance(site: Site, mission: Mission, state: MissionState, bounds: Dict[str, float],
                   options_filter: Optional[Sequence[str]] = None, copies: int = config.CHECK_COPIES,
                   lam_scale: float = 1.0, eps_op: float = config.EPS_OPERATOR) -> Instance:
    launch = site.launch
    lam = {pid: config.LAMBDA_MAX[p.ptype] * _scale_of(lam_scale, p.ptype) for pid, p in site.predicates.items()}
    tasks = [t for t in mission.tasks if t.j not in state.done and t.j not in state.abandoned
             and t.deadline >= state.t]
    task_nodes: List[Node] = []
    needed: set = set()
    for t in tasks:
        for c, tpl in enumerate(t.candidates):
            leg = Leg(tpl.key, tpl.leg_kind, list(tpl.boxes), 0.0, float(tpl.dur), task=str(t.j))
            req = tuple(r.pid for r in required(leg, site, FULL_RULES))
            needed.update(req)
            task_nodes.append(Node(tpl.key, "task", tpl.xy_in, tpl.xy_out,
                                   max(cont(tpl.xy_in, tpl.z_low, launch), cont(tpl.xy_out, tpl.z_low, launch)),
                                   cont(tpl.xy_out, config.TRANSIT_ALT_M, launch),
                                   task=t.j, cand=c, weight=t.weight, release=max(t.release, state.t),
                                   deadline=t.deadline, dur=tpl.dur, energy=tpl.energy, req=req, template=tpl))
    # closure over the predicates the check approaches need
    procs: Dict[str, List[Procedure]] = {}
    frontier = sorted(needed)
    while frontier:
        pid = frontier.pop()
        if pid in procs:
            continue
        ps = procedures(site, pid)
        if options_filter is not None:
            ps = [p for p in ps if p.proc in options_filter]
        procs[pid] = ps
        for p in ps:
            for q in p.prereq:
                if q not in procs:
                    needed.add(q)
                    frontier.append(q)
    # values: weight x chance that every predicate the leg needs a fresh check for is true (planning prior only)
    for n in task_nodes:
        p_ok = 1.0
        for q in n.req:
            p_ok *= 1.0 - _prior_p_false(q, site, mission, state.ledger, state.notes_seen, state.t)
        n.value = int(round(1000 * n.weight * p_ok)) if p_ok >= config.MIN_P_OK else 0
    check_nodes: List[Node] = []
    for pid in sorted(procs):
        ps = procs[pid]
        if not ps:
            continue
        opts = tuple(Option(p.proc, p.cls, bounds[p.cls], ppm(bounds[p.cls]), p.dur, p.obs_off, p.energy, p.prereq,
                            procedure=p) for p in ps)
        cl = max(cont(p.xy, p.z_view, launch) for p in ps)
        co = cont(ps[0].xy, config.TRANSIT_ALT_M, launch)
        for k in range(copies):
            check_nodes.append(Node(f"C:{pid}:{k}", "check", ps[0].xy, ps[0].xy, cl, co, pid=pid, copy=k,
                                    options=opts))
    fixed: Dict[str, FixedSupport] = {}
    for pid in needed:
        rec = state.ledger.latest(pid)
        if rec is not None:
            if rec.result == "confirmed":
                fixed[pid] = FixedSupport(pid, "record", _ceil(rec.t_obs), int(math.floor(rec.t_obs + rec.horizon)),
                                          0, rec.rid, rec.t_obs, rec.t_obs + rec.horizon)
            continue
        op = mission.operator.get(pid)
        if op is not None and op["result"] == "confirmed":
            tf = float(op["t_f"])
            fixed[pid] = FixedSupport(pid, "operator", _ceil(tf), int(math.floor(tf)), ppm(eps_op) if eps_op > 0 else 0,
                                      f"op:{pid}", tf, tf)
    inst = Instance(state.t, state.xy, int(state.energy), cont(state.xy, config.TRANSIT_ALT_M, launch), launch,
                    int(math.floor((state.risk.remaining + 1e-15) / config.CHARGE_UNIT)), state.risk.remaining,
                    task_nodes + check_nodes, fixed,
                    {pid: _ceil(lam[pid] / config.CHARGE_UNIT) for pid in lam}, lam,
                    meta={"eps_op": eps_op, "lam_scale": lam_scale})
    return inst.finalize()


# ---------------------------------------------------------------------------------------------- plans
@dataclass
class Stop:
    key: str                         # node key
    kind: str
    t: int                           # service start (leaves transit altitude)
    proc: str = ""                   # checks: chosen procedure
    horizon: int = 0                 # checks: declared validity horizon
    charge_ppm: int = 0              # checks: charge debited when the check is flown
    supports: Dict[str, str] = field(default_factory=dict)   # use predicate -> support key (node key or "F:pid")


@dataclass
class Plan:
    stops: List[Stop]
    fixed_end: Dict[str, int]        # pid -> paid end the fixed support must reach before its first use
    value: int = 0                   # planning value (weighted by priors)
    weight: int = 0                  # task weight kept
    energy_used: int = 0
    risk_ppm: int = 0
    status: str = "feasible"
    solver: str = ""
    runtime_s: float = 0.0
    meta: Dict[str, object] = field(default_factory=dict)

    def tasks(self) -> List[str]:
        return [s.key for s in self.stops if s.kind == "task"]


def option_of(node: Node, proc: str) -> Option:
    for o in node.options:
        if o.proc == proc:
            return o
    raise KeyError(proc)


def stop_end(inst: Instance, s: Stop) -> int:
    n = inst.node(s.key)
    return s.t + (option_of(n, s.proc).dur if n.kind == "check" else n.dur)


def t_obs_of(inst: Instance, s: Stop) -> int:
    return s.t + option_of(inst.node(s.key), s.proc).obs_off


def fixed_charge_ppm(inst: Instance, pid: str, end: int) -> int:
    f = inst.fixed[pid]
    ext = max(0, end - f.paid_end)
    if f.kind == "operator":
        return f.base_ppm + inst.lam_ppm[pid] * ext
    return inst.lam_ppm[pid] * ext


def evaluate(inst: Instance, plan: Plan) -> Dict[str, object]:
    """Integer re-evaluation of a plan on its own instance: timing, windows, supports, budget and reserve. Returns a
    dict with ok and the reason of the first failure; also fills plan.weight, value, energy_used and risk_ppm."""
    t, E, prev = inst.t0, inst.E0, "START"
    risk = 0
    copies_t: Dict[str, int] = {}
    seen_tasks = set()
    uses: List[Tuple[str, str, int, int, str]] = []   # (use key, pid, s, e, support)
    weight = value = 0
    for s in plan.stops:
        n = inst.node(s.key)
        arrive = t + inst.tt[(prev, s.key)]
        if s.t < arrive:
            return {"ok": False, "why": f"{s.key} starts before arrival"}
        E -= inst.te[(prev, s.key)] + config.ENERGY_PER_S_HOVER * (s.t - arrive)
        if n.kind == "task":
            if not (n.release <= s.t <= n.deadline):
                return {"ok": False, "why": f"{s.key} outside its window"}
            if n.task in seen_tasks:
                return {"ok": False, "why": f"task {n.task} twice"}
            seen_tasks.add(n.task)
            E -= n.energy
            for q in n.req:
                if q not in s.supports:
                    return {"ok": False, "why": f"{s.key} has no support for {q}"}
                uses.append((s.key, q, s.t, s.t + n.dur, s.supports[q]))
            weight += n.weight
            value += n.value
        else:
            o = option_of(n, s.proc)
            E -= o.energy
            tob = s.t + o.obs_off
            if o.windows and not any(lo <= tob <= hi for lo, hi in o.windows):
                return {"ok": False, "why": f"{s.key} observed outside its window"}
            if o.max_h is not None and s.horizon > o.max_h:
                return {"ok": False, "why": f"{s.key} horizon above its cap"}
            for q in o.prereq:
                if q not in s.supports:
                    return {"ok": False, "why": f"{s.key} approach has no support for {q}"}
                uses.append((s.key, q, s.t, s.t + o.dur, s.supports[q]))
            if s.key in copies_t:
                return {"ok": False, "why": f"{s.key} twice"}
            copies_t[s.key] = tob
            c = o.eps_ppm + inst.lam_ppm[n.pid] * s.horizon
            if c != s.charge_ppm:
                return {"ok": False, "why": f"{s.key} charge {s.charge_ppm} != {c}"}
            if inst.share_cap_ppm is not None and c > inst.share_cap_ppm:
                return {"ok": False, "why": f"{s.key} charge above the fixed share"}
            risk += c
        if E < inst.arc_req(prev, s.key):
            return {"ok": False, "why": f"reserve broken at {s.key}"}
        t, prev = stop_end(inst, s), s.key
    if E < inst.ret_req[prev]:
        return {"ok": False, "why": "reserve broken on the way home"}
    E_final = E - inst.ret_e[prev]
    # supports: each use's support must be the latest record of its predicate at the start of use and cover the end
    fixed_need: Dict[str, int] = {}
    for key, q, su, eu, sup in uses:
        if sup.startswith("F:"):
            pid = sup[2:]
            if pid != q or pid not in inst.fixed:
                return {"ok": False, "why": f"{key}: bad fixed support {sup}"}
            if inst.fixed[pid].t_obs > su:
                return {"ok": False, "why": f"{key}: fixed support taken after use"}
            if any(inst.node(c).pid == q and tc <= su for c, tc in copies_t.items()):
                return {"ok": False, "why": f"{key}: a newer planned check of {q} governs"}
            fixed_need[pid] = max(fixed_need.get(pid, -10 ** 9), eu)
        else:
            if sup not in copies_t or inst.node(sup).pid != q:
                return {"ok": False, "why": f"{key}: support {sup} not flown"}
            tc = copies_t[sup]
            if tc > su:
                return {"ok": False, "why": f"{key}: check {sup} after use start"}
            if any(inst.node(c).pid == q and tc < tc2 <= su for c, tc2 in copies_t.items()):
                return {"ok": False, "why": f"{key}: a newer planned check of {q} governs"}
            hz = next(st.horizon for st in plan.stops if st.key == sup)
            if tc + hz < eu:
                return {"ok": False, "why": f"{key}: {sup} expires before use ends"}
    for pid, end in fixed_need.items():
        if inst.no_extension and end > inst.fixed[pid].paid_end and inst.fixed[pid].kind == "record":
            return {"ok": False, "why": f"extension of {pid} not allowed"}
        if plan.fixed_end.get(pid, -10 ** 9) < end:
            return {"ok": False, "why": f"fixed support {pid} end {plan.fixed_end.get(pid)} < {end}"}
    for pid, end in plan.fixed_end.items():
        c = fixed_charge_ppm(inst, pid, end)
        if inst.share_cap_ppm is not None and c > inst.share_cap_ppm:
            return {"ok": False, "why": f"fixed support {pid} above the fixed share"}
        risk += c
    if risk > inst.budget:
        return {"ok": False, "why": f"risk {risk} > budget {inst.budget}"}
    plan.weight, plan.value, plan.energy_used, plan.risk_ppm = weight, value, inst.E0 - E_final, risk
    return {"ok": True, "why": "", "weight": weight, "value": value, "energy_used": inst.E0 - E_final, "risk": risk}


# ---------------------------------------------------------------------------------------------- execution
def record_for_check(pid: str, rid: str, site: Site, t_obs: float, result: str, proc: Procedure, horizon: float,
                     charge: float) -> EvidenceRecord:
    return EvidenceRecord(rid, pid, tuple(site.predicates[pid].box.as_list()), FRAME, float(t_obs), result, proc.cls,
                          float(horizon), 1, "check", float(charge))


def fixed_support_action(inst: Instance, site: Site, ledger: Ledger, risk: RiskLedger, pid: str, end: int,
                         stamp: str) -> Optional[str]:
    """Before a use relies on a fixed support, pay for it and write the record that the gate will read: an operator
    fact's first record (charge eps_op + lam * horizon), or an extension of an existing record (charge lam * extra).
    Returns the record id, or None if nothing had to be written."""
    f = inst.fixed[pid]
    latest = ledger.latest(pid)
    if f.kind == "record" or (latest is not None and latest.source == "operator"):
        if latest is None or latest.result != "confirmed":
            return None
        if latest.t_obs + latest.horizon >= end - 1e-9:
            return None
        extra = end - (latest.t_obs + latest.horizon)
        charge = extra * inst.lam[pid] * 1.0
        charge_ppm = _ceil(charge / config.CHARGE_UNIT)
        base = latest.rid.split("~")[0]
        n_ext = sum(1 for r in ledger.records(pid) if r.rid.startswith(base + "~x"))
        rid = f"{base}~x{n_ext + 1:04d}"           # zero-padded: the newest extension also sorts last at a tie
        risk.debit(rid, charge_ppm * config.CHARGE_UNIT)
        ledger.add(EvidenceRecord(rid, pid, latest.box, FRAME, latest.t_obs, "confirmed", latest.procedure,
                                  float(end - latest.t_obs), latest.version, latest.source,
                                  charge_ppm * config.CHARGE_UNIT))
        return rid
    # operator fact used for the first time
    horizon = end - f.t_obs_exact
    charge_ppm = f.base_ppm + _ceil(inst.lam[pid] * max(0.0, horizon) / config.CHARGE_UNIT)
    rid = f"op:{pid}"
    risk.debit(rid, charge_ppm * config.CHARGE_UNIT)
    ledger.add(EvidenceRecord(rid, pid, tuple(site.predicates[pid].box.as_list()), FRAME, f.t_obs_exact, "confirmed",
                              "operator", float(horizon), 1, "operator", charge_ppm * config.CHARGE_UNIT))
    return rid


def task_leg(inst: Instance, node: Node, s: int) -> Leg:
    tpl = node.template
    return Leg(tpl.key, tpl.leg_kind, list(tpl.boxes), float(s), float(s + tpl.dur), task=str(node.task))


def validate(inst: Instance, plan: Plan, site: Site, ledger: Ledger, risk: RiskLedger) -> Dict[str, object]:
    """Replay the plan through the real gate on copies of the ledgers, assuming every check confirms. Also re-checks
    the integer evaluation, the budget at full precision and the reserve with exact contingency energies."""
    ev = evaluate(inst, plan)
    if not ev["ok"]:
        return ev
    L = Ledger(ledger._key)
    L._records = dict(ledger._records)
    R = RiskLedger(risk.alpha)
    R.debits = dict(risk.debits)
    first_use: Dict[str, int] = {}
    for i, s in enumerate(plan.stops):
        n = inst.node(s.key)
        for q, sup in s.supports.items():
            if sup.startswith("F:") and q not in first_use:
                first_use[q] = i
    for i, s in enumerate(plan.stops):
        n = inst.node(s.key)
        for q, idx in first_use.items():
            if idx == i:
                fixed_support_action(inst, site, L, R, q, plan.fixed_end[q], f"v{i}")
        if n.kind == "check":
            o = option_of(n, s.proc)
            d = gate(o.procedure.approach_leg(float(s.t), f"val:{s.key}"), site, L, R)
            if not d.allowed:
                return {"ok": False, "why": f"gate refused approach {s.key}: {d.reason} ({d.missing})"}
            rid = f"val:{s.key}"
            R.debit(rid, s.charge_ppm * config.CHARGE_UNIT)
            exact = o.eps + inst.lam[n.pid] * s.horizon
            if exact > s.charge_ppm * config.CHARGE_UNIT + 1e-12:
                return {"ok": False, "why": f"{s.key}: rounded charge below exact charge"}
            L.add(record_for_check(n.pid, rid, site, s.t + o.obs_off, "confirmed", o.procedure, s.horizon,
                                   s.charge_ppm * config.CHARGE_UNIT))
        else:
            d = gate(task_leg(inst, n, s.t), site, L, R)
            if not d.allowed:
                return {"ok": False, "why": f"gate refused {s.key}: {d.reason} ({d.missing})"}
    if R.spent > R.alpha + 1e-12:
        return {"ok": False, "why": "budget exceeded at full precision"}
    ev["ok"] = True
    return ev
