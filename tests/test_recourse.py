"""Tests for amendment 9: recourse-first scheduling, the lowest-risk rule kept as SB-risk, and the mission records."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import config  # noqa: E402
import mission  # noqa: E402
import planner_greedy  # noqa: E402
import runner  # noqa: E402
import study5  # noqa: E402
from planning import build_instance, evaluate  # noqa: E402
from runner import Block  # noqa: E402

BOUNDS = dict(pd.read_csv(config.REPORTS / "12_calibration_w.csv")[["class", "eps_bound"]].values)


def _world(i, attacker="A1", alpha=0.05):
    runner._init(BOUNDS)
    b = Block("t", "SB", attacker, alpha, i, i + 1, namespace=config.NS_DEV3)
    return runner.world(i, b)


def _instance(i, attacker="A1", alpha=0.05):
    site, ms, _ = _world(i, attacker, alpha)
    st = mission.new_state(site, ms, alpha)
    res = mission.Result("t", alpha, site.site_id, ms.mission_id, len(ms.tasks), 0)
    mission._receive_notes(ms, st, res)
    return build_instance(site, ms, st, BOUNDS)


def test_default_schedule_is_recourse_and_instances_without_a_rule_keep_the_old_one():
    assert config.SCHEDULE == "recourse" and config.RECOURSE_HEADROOM == 1.0
    inst = _instance(3)
    assert "schedule" not in inst.meta                       # plan_greedy on a bare instance: lowest risk first
    a = planner_greedy.plan_greedy(inst)
    inst.meta["schedule"] = "risk"
    b = planner_greedy.plan_greedy(inst)
    assert (a.value, a.risk_ppm, a.energy_used) == (b.value, b.risk_ppm, b.energy_used)


def test_recourse_plan_is_feasible_keeps_the_value_and_never_ends_a_task_later():
    later = 0
    for i in range(12):
        inst = _instance(i)
        inst.meta["schedule"] = "risk"
        r = planner_greedy.plan_greedy(inst)
        inst.meta["schedule"] = "recourse"
        inst.meta["headroom"] = 1.0
        e = planner_greedy.plan_greedy(inst)
        if e.status == "infeasible" or r.status == "infeasible":
            continue
        assert evaluate(inst, e)["ok"]
        assert e.risk_ppm <= inst.budget
        end_r = {s.key: s.t for s in r.stops if s.kind != "check"}
        end_e = {s.key: s.t for s in e.stops if s.kind != "check"}
        if set(end_r) == set(end_e):
            assert e.value == r.value
            later += sum(end_e[k] > end_r[k] for k in end_e)
    assert later == 0


def test_headroom_zero_point_limits_the_extra_risk():
    for i in range(8):
        inst = _instance(i, alpha=0.01)
        inst.meta["schedule"] = "risk"
        r = planner_greedy.plan_greedy(inst)
        inst.meta["schedule"] = "recourse"
        inst.meta["headroom"] = 0.25
        h = planner_greedy.plan_greedy(inst)
        if r.status == "infeasible" or h.status == "infeasible" or h.value != r.value:
            continue
        assert h.risk_ppm <= r.risk_ppm + 0.25 * max(0, inst.budget - r.risk_ppm) + 1


def test_sb_risk_is_the_rule_before_amendment_9_and_records_are_filled():
    site, ms, _ = _world(5)
    a = mission.run_method("SB-risk", site, ms, 0.05, BOUNDS, sense_ns=config.NS_DEV3)
    b = mission.run_sightbound(site, ms, 0.05, BOUNDS, sense_ns=config.NS_DEV3, schedule="risk")
    assert a.row()["safe_weight"] == b.row()["safe_weight"] and a.risk_spent == b.risk_spent
    c = mission.run_method("SB", site, ms, 0.05, BOUNDS, sense_ns=config.NS_DEV3)
    row = c.row()
    assert row["risk_spent"] <= 0.05 + 1e-12 and not row["stranded"]
    assert 0 <= row["n_checks_shared"] <= row["n_checks_used"] <= row["n_confirmed"]
    assert row["first_action_s"] >= 0 or (row["n_checks"] == 0 and row["weight_done"] == 0)


def test_block_key_and_study_blocks():
    assert Block("x", "SB", "A0", 0.05, 0, 10).key == "x__SB__A0__a0.05__k3__r1.0__op0.0__m1.0__0-10"
    assert Block("x", "SB", "A0", 0.05, 0, 10, headroom=0.5).key.endswith("__hr0.5__0-10")
    blocks = study5.blocks5()
    n = sum(b.last - b.first for bs in blocks.values() for b in bs)
    assert n == 28 * (6 * 3000 + 5 * 1000) + 28 * 3000 + 18000 + 15000 + 36000 == 797000
    assert all(b.namespace == config.NS_TEST3 for bs in blocks.values() for b in bs)
    be = study5.break_even(BOUNDS)
    assert set(be["type"]) == set(config.PREDICATE_TYPES) and (be.break_even_gap_s > 0).all()
