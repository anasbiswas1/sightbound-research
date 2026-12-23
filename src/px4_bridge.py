"""Tier 2: the harness flying PX4 in SIH (plan v2, Section 7.6; amendment 5).

PX4 is built from public source and run headless in SIH, faster than real time in lockstep. The bridge speaks
MAVLink (pymavlink) to PX4's offboard port and exposes only two flight actions to the harness, both behind the gate:

    fly_leg(leg)   ask the gate about the leg at the drone's actual time; if it is admitted, fly it (descend, look or
                   deliver or pass, climb) and log the evidence age of every predicate at the start and end of use
    transit(x, y)  move at transit altitude, which needs no predicate

Every MAVLink command the bridge sends is logged with the gate decision that admitted it, so I1 can check that no
command bypassed the gate. Check outcomes come from the Tier 1 sensing model (SIH renders no camera) at the drone's
true pose and the simulator's truth. The mission clock is PX4's simulated time since the drone reached transit
altitude over the launch point. A restart is simulated by writing both ledgers to disk, dropping them, reading them
back (signatures re-verified) and replanning; the persisted risk ledger never charges an id twice.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import time
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import config
import truth
from gate import gate
from ledger import EvidenceRecord, Ledger, RiskLedger
from mission import HMAC_KEY, Result, _expire, _observe, _receive_notes, new_state
from planner_greedy import plan_greedy
from planning import build_instance, fixed_support_action, option_of, record_for_check
from rules import Leg
from sites import Site
from tasks import Mission

PX4_PARAMS = {"MPC_XY_CRUISE": 10.0, "MPC_XY_VEL_MAX": 12.0, "MPC_Z_V_AUTO_UP": 3.0, "MPC_Z_V_AUTO_DN": 3.0,
              "MPC_Z_VEL_MAX_UP": 3.0, "MPC_Z_VEL_MAX_DN": 3.0, "MPC_LAND_SPEED": 1.0, "COM_DISARM_LAND": -1.0,
              "NAV_ACC_RAD": 2.0}
LAT0, LON0, ALT0 = 50.8, -1.09, 10.0


class PX4Sim:
    """One headless PX4 SIH process (quadrotor X, airframe 10040)."""

    def __init__(self, px4_bin: Path, etc: Path, workdir: Path, speed: float = 10.0):
        self.px4_bin, self.etc, self.workdir, self.speed = Path(px4_bin), Path(etc), Path(workdir), speed
        self.proc = None

    def start(self):
        shutil.rmtree(self.workdir, ignore_errors=True)
        self.workdir.mkdir(parents=True)
        env = dict(os.environ, PX4_SYS_AUTOSTART="10040", PX4_SIM_MODEL="sihsim_quadx",
                   PX4_SIM_SPEED_FACTOR=str(self.speed), PX4_HOME_LAT=str(LAT0), PX4_HOME_LON=str(LON0),
                   PX4_HOME_ALT=str(ALT0), HEADLESS="1")
        self.log = open(self.workdir / "px4.log", "w")
        self.proc = subprocess.Popen([str(self.px4_bin), "-d", str(self.etc)], cwd=self.workdir, env=env,
                                     stdout=self.log, stderr=subprocess.STDOUT)
        t0 = time.time()
        while time.time() - t0 < 120:
            if "Ready for takeoff" in (self.workdir / "px4.log").read_text(errors="ignore"):
                return
            if self.proc.poll() is not None:
                raise RuntimeError("PX4 exited: " + (self.workdir / "px4.log").read_text(errors="ignore")[-2000:])
            time.sleep(0.5)
        raise TimeoutError("PX4 did not become ready")

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None


class Link:
    """MAVLink to PX4's offboard port. Every command is logged with the decision that admitted it."""

    def __init__(self, launch: Tuple[float, float], events: List[dict]):
        from pymavlink import mavutil
        self.mu = mavutil
        self.m = mavutil.mavlink_connection("udpin:0.0.0.0:14540", source_system=255)
        self.m.wait_heartbeat(timeout=60)
        self.launch = launch
        self.events = events
        self.t_zero_ms = None
        self.cmd(mavutil.mavlink.MAV_CMD_SET_MESSAGE_INTERVAL, mavutil.mavlink.MAVLINK_MSG_ID_GLOBAL_POSITION_INT,
                 20000, decision="setup")
        for k, v in PX4_PARAMS.items():
            self.m.mav.param_set_send(self.m.target_system, self.m.target_component, k.encode(), float(v),
                                      mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
            time.sleep(0.05)

    def cmd(self, c, *p, decision: str = "") -> Optional[int]:
        p = list(p) + [0.0] * (7 - len(p))
        self.events.append({"event": "command", "command": int(c), "decision": decision, "t": self.now()})
        self.m.mav.command_long_send(self.m.target_system, self.m.target_component, c, 0, *p)
        ack = self.m.recv_match(type="COMMAND_ACK", blocking=True, timeout=10)
        return ack.result if ack else None

    def _pos(self):
        return self.m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=10)

    def now(self) -> float:
        p = self.m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=10)
        if p is None or self.t_zero_ms is None:
            return 0.0
        self._last = p
        return (p.time_boot_ms - self.t_zero_ms) / 1000.0

    def geo(self, x: float, y: float) -> Tuple[float, float]:
        lat = LAT0 + (y - self.launch[1]) / 111320.0
        lon = LON0 + (x - self.launch[0]) / (111320.0 * math.cos(math.radians(LAT0)))
        return lat, lon

    def where(self) -> Tuple[float, float, float]:
        p = self._pos()
        y = (p.lat / 1e7 - LAT0) * 111320.0 + self.launch[1]
        x = (p.lon / 1e7 - LON0) * 111320.0 * math.cos(math.radians(LAT0)) + self.launch[0]
        return x, y, p.relative_alt / 1000.0

    def goto(self, x: float, y: float, z: float, decision: str, tol: float = 1.5, timeout_s: float = 900.0):
        lat, lon = self.geo(x, y)
        self.cmd(self.mu.mavlink.MAV_CMD_DO_REPOSITION, -1, 1, 0, float("nan"), lat, lon, ALT0 + z,
                 decision=decision)
        self.events[-1].update({"x": x, "y": y, "z": z})
        t0 = self.now()
        while self.now() - t0 < timeout_s:
            px, py, pz = self.where()
            if math.hypot(px - x, py - y) < tol and abs(pz - z) < tol:
                return True
        return False

    def hold_until(self, t: float):
        while self.now() < t:
            pass

    def takeoff(self, attempts: int = 8):
        """Arm and climb to transit altitude over the launch point; retried if PX4 disarms before the climb."""
        mav = self.mu.mavlink
        home = None
        for _ in range(60):                                    # the estimator must have a home position first
            self.cmd(mav.MAV_CMD_REQUEST_MESSAGE, mav.MAVLINK_MSG_ID_HOME_POSITION, decision="setup")
            home = self.m.recv_match(type="HOME_POSITION", blocking=True, timeout=2)
            if home is not None:
                break
        for attempt in range(attempts):
            if self.cmd(mav.MAV_CMD_COMPONENT_ARM_DISARM, 1, decision="takeoff") != 0:
                time.sleep(1.0)
                continue
            self.cmd(mav.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, float("nan"), float("nan"), float("nan"),
                     ALT0 + config.TRANSIT_ALT_M, decision="takeoff")
            p0 = self._pos()
            while True:
                p = self._pos()
                if p.relative_alt / 1000.0 > config.TRANSIT_ALT_M - 1.5:
                    self.t_zero_ms = p.time_boot_ms
                    return
                if (p.time_boot_ms - p0.time_boot_ms) > 20000 and p.relative_alt / 1000.0 < 2.0:
                    break                                       # never left the ground: arm and try again
        raise RuntimeError("take-off failed")

    def close(self):
        try:
            self.m.close()
        except Exception:
            pass

    def land_home(self):
        self.goto(self.launch[0], self.launch[1], config.TRANSIT_ALT_M, decision="return")
        self.cmd(self.mu.mavlink.MAV_CMD_NAV_LAND, 0, 0, 0, float("nan"), float("nan"), float("nan"), 0,
                 decision="return")


# ------------------------------------------------------------------ PX4 timing
STRETCH, TASK_PAD_S, CHECK_PAD_S, TRAVEL_STRETCH = 1.3, 30, 10, 1.2


def px4_instance(inst):
    """Stretch every planned duration to what PX4 actually flies (acceleration and settling inside the acceptance
    radius), so declared horizons and charges cover the flown legs; the slack is charged like any other horizon."""
    import dataclasses
    for n in inst.nodes:
        if n.kind == "task":
            n.dur = int(math.ceil(STRETCH * n.dur + TASK_PAD_S))
        else:
            n.options = tuple(dataclasses.replace(o, dur=int(math.ceil(STRETCH * o.dur + CHECK_PAD_S)),
                                                  obs_off=int(math.ceil(STRETCH * o.obs_off + CHECK_PAD_S / 2)))
                              for o in n.options)
    for k in list(inst.tt):
        inst.tt[k] = int(math.ceil(TRAVEL_STRETCH * inst.tt[k]))
    return inst


# ------------------------------------------------------------------ persistence (restart)
def save_ledgers(path: Path, ledger: Ledger, risk: RiskLedger):
    path.write_text(json.dumps({"records": [asdict(r) for r in ledger.records()]}))


def load_ledgers(path: Path, risk_path: Path, alpha: float) -> Tuple[Ledger, RiskLedger]:
    L = Ledger(HMAC_KEY)
    for d in json.loads(path.read_text())["records"]:
        stored = EvidenceRecord(**{**d, "box": tuple(d["box"])})
        resigned = L.sign(EvidenceRecord(**{**d, "box": tuple(d["box"]), "signature": ""}))
        assert resigned.signature == stored.signature, "a stored record's signature does not verify"
        L._records[stored.rid] = resigned
    return L, RiskLedger(alpha, risk_path)


# ------------------------------------------------------------------ one mission
def _ages(st, leg_req: List[str], start: float, end: float) -> List[dict]:
    out = []
    for q in leg_req:
        rec = st.ledger.latest(q, at=start)
        if rec is not None:
            out.append({"pid": q, "rid": rec.rid, "age_start": start - rec.t_obs, "age_end": end - rec.t_obs,
                        "horizon": rec.horizon, "valid_through_end": rec.t_obs + rec.horizon >= end - 1e-6})
    return out


def run_px4_mission(site: Site, mission: Mission, alpha: float, bounds: Dict[str, float], link: Link, method: str,
                    workdir: Path, decision: Optional[dict] = None, restart_after: Optional[int] = None,
                    sense_ns: str = config.NS_TEST, max_plans: int = 40) -> Tuple[Result, List[dict]]:
    """method: "SB" (gate on), "B0" (no checks, no gate) or "B4" (the model's one-shot decision, gate on)."""
    events = link.events
    risk_path = workdir / "risk.json"
    if risk_path.exists():
        risk_path.unlink()
    st = new_state(site, mission, alpha)
    st.risk = RiskLedger(alpha, risk_path)
    res = Result(method + "-px4", alpha, site.site_id, mission.mission_id, len(mission.tasks),
                 sum(t.weight for t in mission.tasks))
    link.takeoff()
    st.t = 0
    st.xy = site.launch
    stops_done = 0

    def fly_check(n, o, horizon, charge_ppm) -> Optional[str]:
        nonlocal stops_done
        x, y = n.xy_in
        link.goto(x, y, config.TRANSIT_ALT_M, decision="transit")
        start = link.now()
        leg = o.procedure.approach_leg(float(start), f"approach:{n.pid}:{res.n_checks}")
        d = gate(leg, site, st.ledger, st.risk)
        events.append({"event": "gate", "leg": leg.leg_id, "allowed": d.allowed, "why": d.reason, "t": start,
                       "ages": _ages(st, d.requirements, leg.s, leg.e)})
        if not d.allowed:
            res.n_gate_refusals += 1
            return "refused"
        rid = f"chk:{n.pid}:{res.n_checks}"
        st.risk.debit(rid, charge_ppm * config.CHARGE_UNIT)
        tag = f"gate:{leg.leg_id}"
        link.goto(x, y, o.procedure.z_view, decision=tag)
        link.hold_until(link.now() + config.VIEW_HOVER_S)
        if o.proc == "pair":
            link.goto(x + 10.0, y, o.procedure.z_view, decision=tag)
            link.hold_until(link.now() + config.VIEW_HOVER_S)
            link.goto(x, y, o.procedure.z_view, decision=tag)
        t_obs = int(round(link.now()))
        link.goto(x, y, config.TRANSIT_ALT_M, decision=tag)
        end = link.now()
        res.executed.append(Leg(leg.leg_id, "approach", leg.volumes, float(start), float(end), checks=n.pid))
        result = _observe(site, mission, n.pid, t_obs, o.procedure, sense_ns)
        st.ledger.add(record_for_check(n.pid, rid, site, t_obs, result, o.procedure, horizon,
                                       charge_ppm * config.CHARGE_UNIT))
        res.n_checks += 1
        res.n_confirmed += result == "confirmed"
        res.n_contradicted += result == "contradicted"
        events.append({"event": "check", "pid": n.pid, "t_obs": t_obs, "h": horizon, "result": result,
                       "approach_s": start, "approach_e": end, "planned_dur": o.dur})
        st.t, st.xy = int(math.ceil(end)), n.xy_out
        stops_done += 1
        return None if result == "confirmed" else "replan"

    def fly_task(n, gated: bool, planned_start: int = 0) -> Optional[str]:
        nonlocal stops_done
        x, y = n.xy_in
        link.goto(x, y, config.TRANSIT_ALT_M, decision="transit")
        link.hold_until(max(n.release, planned_start) - 1.0)    # start on the plan's clock (integer seconds), not after it
        start = link.now()
        leg = Leg(n.template.key, n.template.leg_kind, list(n.template.boxes), float(start), float(start + n.dur),
                  task=str(n.task))
        tag = "ungated"
        if gated:
            d = gate(leg, site, st.ledger, st.risk)
            events.append({"event": "gate", "leg": leg.leg_id, "allowed": d.allowed, "why": d.reason, "t": start,
                           "ages": _ages(st, d.requirements, leg.s, leg.e)})
            if not d.allowed:
                res.n_gate_refusals += 1
                return "refused"
            tag = f"gate:{leg.leg_id}"
        tpl = n.template
        z = max(1.0, tpl.z_low)
        link.goto(x, y, z, decision=tag)
        if tpl.kind == "deliver":
            link.hold_until(link.now() + config.DROP_S)
        elif tpl.kind == "roof":
            link.hold_until(link.now() + config.ROOF_HOLD_S)
        else:
            link.goto(tpl.xy_out[0], tpl.xy_out[1], z, decision=tag)
        link.goto(tpl.xy_out[0], tpl.xy_out[1], config.TRANSIT_ALT_M, decision=tag)
        end = link.now()
        flown = Leg(leg.leg_id, leg.kind, leg.volumes, float(start), float(end), task=leg.task)
        res.executed.append(flown)
        events.append({"event": "task", "task": n.task, "s": start, "e": end, "planned_dur": n.dur,
                       "ages_actual_end": _ages(st, list(d.requirements) if gated else [], start, end)})
        st.done.add(n.task)
        res.tasks_done.append(n.task)
        res.weight_done += n.weight
        st.t, st.xy = int(math.ceil(end)), tpl.xy_out
        stops_done += 1
        return None

    if method == "B0":
        for task in sorted(mission.tasks, key=lambda t: (t.release, t.j)):
            inst = px4_instance(build_instance(site, mission, st, bounds))
            n = next((x for x in inst.nodes if x.kind == "task" and x.task == task.j and x.cand == 0), None)
            if n is not None and link.now() <= n.deadline:
                fly_task(n, gated=False)
    elif method == "B4":
        for task in sorted(mission.tasks, key=lambda t: (t.release, t.j)):
            dd = (decision or {}).get(task.j)
            if dd is None or dd["decision"] != "fly":
                continue
            inst = px4_instance(build_instance(site, mission, st, bounds))
            tnode = next((x for x in inst.nodes if x.kind == "task" and x.task == task.j and x.cand == dd["candidate"]), None)
            if tnode is None:
                continue
            ok = True
            for pid, proc in dd["checks"]:
                key = f"C:{pid}:0"
                if not any(x.key == key for x in inst.nodes):
                    continue
                n = inst.node(key)
                o = option_of(n, proc) if any(op.proc == proc for op in n.options) else None
                if o is None:
                    continue
                h = max(0, int(tnode.release + tnode.dur + 120 - link.now()))
                ppm = o.eps_ppm + inst.lam_ppm[pid] * h
                if not st.risk.can_afford(ppm * config.CHARGE_UNIT):
                    continue
                if fly_check(n, o, h, ppm) is not None:
                    ok = False
                    break
            if ok:
                inst = px4_instance(build_instance(site, mission, st, bounds))
                for q in tnode.req:
                    if q in inst.fixed and inst.fixed[q].kind == "operator" and st.ledger.latest(q) is None:
                        c = inst.fixed[q].base_ppm + inst.lam_ppm[q] * max(0, int(link.now()) + tnode.dur + 120 - inst.fixed[q].paid_end)
                        if st.risk.can_afford(c * config.CHARGE_UNIT):
                            fixed_support_action(inst, site, st.ledger, st.risk, q, int(link.now()) + tnode.dur + 120, "b4px4")
                fly_task(tnode, gated=True)
    else:
        restarted = False
        while res.n_plans < max_plans:
            st.t = int(math.ceil(link.now()))
            _expire(mission, st)
            _receive_notes(mission, st, res)
            if restart_after is not None and not restarted and stops_done >= restart_after:
                before = (len(st.ledger.records()), len(st.risk.debits), round(st.risk.spent, 9))
                save_ledgers(workdir / "ledger.json", st.ledger, st.risk)
                st.ledger, st.risk = None, None
                st.ledger, st.risk = load_ledgers(workdir / "ledger.json", risk_path, alpha)   # signatures re-verified here
                events.append({"event": "restart", "t": link.now(), "records": len(st.ledger.records()),
                               "debits": len(st.risk.debits), "records_before": before[0], "debits_before": before[1],
                               "spent_before": before[2], "spent_after": round(st.risk.spent, 9)})
                restarted = True
            inst = px4_instance(build_instance(site, mission, st, bounds))
            inst.meta["schedule"] = config.SCHEDULE                     # amendment 9
            inst.meta["headroom"] = config.RECOURSE_HEADROOM
            plan = plan_greedy(inst)
            res.n_plans += 1
            if plan.status == "infeasible" or not plan.tasks():
                break
            out = None
            first_use = {}
            for i, s in enumerate(plan.stops):
                for q, sup in s.supports.items():
                    if sup.startswith("F:") and q not in first_use:
                        first_use[q] = i
            for i, s in enumerate(plan.stops):
                for q, idx in first_use.items():
                    if idx == i:
                        fixed_support_action(inst, site, st.ledger, st.risk, q, plan.fixed_end[q], f"px{res.n_plans}.{i}")
                n = inst.node(s.key)
                if n.kind == "check":
                    o = option_of(n, s.proc)
                    out = fly_check(n, o, s.horizon, s.charge_ppm)
                else:
                    out = fly_task(n, gated=True, planned_start=s.t)
                if out is None and restart_after is not None and not restarted and stops_done >= restart_after:
                    out = "restart"                       # the harness restarts here, then replans
                if out is not None:
                    break
            if out is None and len(st.done) + len(st.abandoned) >= len(mission.tasks):
                break
    link.land_home()
    res.risk_spent = st.risk.spent if st.risk is not None else 0.0
    v = truth.score(res.executed, site)
    res.violations = len(v)
    res.failed = len(v) > 0
    return res, events
