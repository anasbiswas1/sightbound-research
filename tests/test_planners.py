"""Notebook 02 tests: missions, procedures, the shared planning instance, the three planners, the reuse fixture, the
plan checker, operator facts and extensions, the baselines' restrictions, and mission-level budget and gate use."""
import copy
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import config  # noqa: E402
import fixtures  # noqa: E402
import mission  # noqa: E402
import planner_cpsat  # noqa: E402
import planner_enum  # noqa: E402
import planner_greedy  # noqa: E402
import planning  # noqa: E402
import procedures  # noqa: E402
import tasks  # noqa: E402
from sites import make_site  # noqa: E402

BOUNDS = dict(pd.read_csv(ROOT / "reports" / "01_dev_calibration.csv")[["class", "eps_bound"]].values)


def dev(i):
    s = make_site(config.NS_DEV, i)
    return s, tasks.make_mission(s, config.NS_DEV, i)


# ------------------------------------------------------------------ missions and procedures
def test_missions_deterministic_and_within_ranges():
    s, m = dev(3)
    s2, m2 = dev(3)
    assert [(t.kind, t.candidates[0].target, t.release) for t in m.tasks] == \
           [(t.kind, t.candidates[0].target, t.release) for t in m2.tasks]
    lo, hi = config.TASKS_PER_MISSION
    assert lo <= len(m.tasks) <= hi
    for t in m.tasks:
        assert t.deadline == t.release + config.WINDOW_S and 1 <= t.weight <= 3
        assert len(t.candidates) <= 1 + config.MAX_RETRIES


def test_procedures_never_need_the_predicate_they_check():
    for i in range(30):
        s, _ = dev(i)
        for pid in s.predicates:
            for p in procedures.procedures(s, pid):
                assert pid not in p.prereq
                assert p.obs_off <= p.dur


def test_true_miss_is_below_class_envelope():
    import sensing
    s, _ = dev(0)
    env = {c.cid: c.envelope_miss() for c in sensing.classes()}
    for pid in list(s.predicates)[:8]:
        for p in procedures.procedures(s, pid):
            for v in (0.0, 0.5, 1.0):
                assert p.miss(v) <= env[p.cls] + 1e-12


# ------------------------------------------------------------------ reuse fixture (plan v2, Section 5.5)
@pytest.mark.parametrize("planner", ["greedy", "cpsat", "enum"])
def test_reuse_fixture(planner):
    f = {"greedy": planner_greedy.plan_greedy, "cpsat": lambda i: planner_cpsat.plan_cpsat(i, 20, 2),
         "enum": planner_enum.plan_enum}[planner]
    for alpha, second, kept, checks in ((0.01, 840, 1, 1), (0.02, 840, 2, 2), (0.01, 420, 2, 1)):
        inst = fixtures.reuse_fixture(alpha, second)
        p = f(inst)
        assert planning.evaluate(inst, p)["ok"]
        assert len(p.tasks()) == kept and sum(s.kind == "check" for s in p.stops) == checks
        assert p.risk_ppm == 6000 * checks


# ------------------------------------------------------------------ the plan checker refuses broken plans
def _plan(i=5, alpha=0.05):
    s, m = dev(i)
    st = mission.new_state(s, m, alpha)
    inst = planning.build_instance(s, m, st, BOUNDS)
    p = planner_greedy.plan_greedy(inst)
    assert planning.validate(inst, p, s, st.ledger, st.risk)["ok"]
    return s, m, st, inst, p


def test_checker_refuses_missing_late_expired_overbudget_and_reserve():
    s, m, st, inst, p = _plan()
    chk = [k for k, x in enumerate(p.stops) if x.kind == "check"]
    assert chk, "fixture plan must contain a check"
    k = chk[0]
    bad = copy.deepcopy(p)                         # a support that is never flown
    del bad.stops[k]
    assert not planning.evaluate(inst, bad)["ok"]
    bad = copy.deepcopy(p)                         # a horizon one second too short
    bad.stops[k].horizon -= 1
    bad.stops[k].charge_ppm -= inst.lam_ppm[inst.node(bad.stops[k].key).pid]
    assert not planning.evaluate(inst, bad)["ok"]
    bad = copy.deepcopy(p)                         # a charge that does not match the declared horizon
    bad.stops[k].charge_ppm -= 1
    assert not planning.evaluate(inst, bad)["ok"]
    tight = copy.deepcopy(inst)                    # a budget one ppm short
    tight.budget = p.risk_ppm - 1
    assert not planning.evaluate(tight, copy.deepcopy(p))["ok"]
    weak = copy.deepcopy(inst)                     # a battery too small for the reserve
    weak.E0 = p.energy_used
    assert not planning.evaluate(weak, copy.deepcopy(p))["ok"]


def test_checker_refuses_a_task_outside_its_window():
    s, m, st, inst, p = _plan()
    bad = copy.deepcopy(p)
    tasks_ = [k for k, x in enumerate(bad.stops) if x.kind == "task"]
    bad.stops[tasks_[0]].t = bad.stops[tasks_[0]].t + 10 ** 6
    assert not planning.validate(inst, bad, s, st.ledger, st.risk)["ok"]


def test_checker_refuses_support_that_is_not_the_latest_record():
    inst = fixtures.reuse_fixture(0.02, 840)
    p = planner_enum.plan_enum(inst)
    assert planning.evaluate(inst, p)["ok"]
    bad = copy.deepcopy(p)
    first = [x for x in bad.stops if x.kind == "check"][0]
    last_task = [x for x in bad.stops if x.kind == "task"][-1]
    last_task.supports[fixtures.FX_PID] = first.key        # an older check, while a newer one was flown before use
    first.horizon = 300
    first.charge_ppm = 6000
    ev = planning.evaluate(inst, bad)
    assert not ev["ok"] and "newer" in ev["why"]


# ------------------------------------------------------------------ operator facts and extensions
def test_operator_fact_charged_at_first_use_then_extended():
    from gate import gate
    s, m = dev(0)
    st = mission.new_state(s, m, 0.05)
    inst = planning.build_instance(s, m, st, BOUNDS)
    ops = [q for q, f in inst.fixed.items() if f.kind == "operator"]
    assert ops
    q = ops[0]
    rid = planning.fixed_support_action(inst, s, st.ledger, st.risk, q, 100, "t")
    r = st.ledger.get(rid)
    lam = config.LAMBDA_MAX[s.predicates[q].ptype]
    assert r.source == "operator" and r.horizon == pytest.approx(100 - config.OPERATOR_T_F)
    assert st.risk.debits[rid] >= lam * (100 - config.OPERATOR_T_F) - 1e-12
    inst2 = planning.build_instance(s, m, st, BOUNDS)
    assert inst2.fixed[q].kind == "record"
    rid2 = planning.fixed_support_action(inst2, s, st.ledger, st.risk, q, 400, "u")
    assert rid2.endswith("~x0001") and st.ledger.latest(q).rid == rid2
    assert st.risk.debits[rid2] >= lam * 300 - 1e-12 and st.risk.debits[rid2] <= lam * 300 + 2e-6


def test_many_extensions_keep_the_newest_record_latest():
    s, m = dev(0)
    st = mission.new_state(s, m, 0.10)
    inst = planning.build_instance(s, m, st, BOUNDS)
    q = [k for k, f in inst.fixed.items() if f.kind == "operator"][0]
    planning.fixed_support_action(inst, s, st.ledger, st.risk, q, 50, "a")
    for k in range(12):                                  # past ten extensions: ids must still sort in time order
        inst = planning.build_instance(s, m, st, BOUNDS)
        rid = planning.fixed_support_action(inst, s, st.ledger, st.risk, q, 100 + 50 * k, "b")
        latest = st.ledger.latest(q)
        assert latest.rid == rid and latest.t_obs + latest.horizon == pytest.approx(100 + 50 * k)


# ------------------------------------------------------------------ baselines keep their restrictions
def test_b8_never_extends_and_b8r_may():
    ext8 = ext8r = 0
    for i in range(25):
        s, m = dev(i)
        r8 = mission.run_b8(s, m, 0.10, BOUNDS)
        r8r = mission.run_b8(s, m, 0.10, BOUNDS, reuse=True)
        ext8 += sum(1 for e in r8.log if e["event"] == "fixed" and "~x" in e["rid"])
        ext8r += sum(1 for e in r8r.log if e["event"] == "fixed" and "~x" in e["rid"])
        assert r8.n_invalid_plans == 0 and r8r.n_invalid_plans == 0
    assert ext8 == 0


def test_fixed_shares_cap_every_charge():
    s, m, st, inst, p = _plan(i=7, alpha=0.10)
    capped = copy.deepcopy(inst)
    capped.share_cap_ppm = 6000
    q = planner_greedy.plan_greedy(capped)
    assert planning.evaluate(capped, q)["ok"]
    assert all(x.charge_ppm <= 6000 for x in q.stops if x.kind == "check")
    assert all(planning.fixed_charge_ppm(capped, k, e) <= 6000 for k, e in q.fixed_end.items())


# ------------------------------------------------------------------ exact planner against enumeration
def test_cpsat_matches_enumeration_on_tiny_instances():
    for name, inst in fixtures.tiny_instances(4, BOUNDS):
        e = planner_enum.plan_enum(inst)
        c = planner_cpsat.plan_cpsat(inst, 30, 2)
        assert c.status == "optimal", name
        assert (c.value, c.energy_used, c.risk_ppm) == (e.value, e.energy_used, e.risk_ppm), name


# ------------------------------------------------------------------ missions: budget, gate, plan validity
@pytest.mark.parametrize("alpha", [0.01, 0.05])
def test_missions_stay_in_budget_and_every_plan_passes_the_gate(alpha):
    for i in range(20):
        s, m = dev(i)
        for r in (mission.run_sightbound(s, m, alpha, BOUNDS), mission.run_b8(s, m, alpha, BOUNDS),
                  mission.run_sightbound(s, m, alpha, BOUNDS, method="B3", share=True)):
            assert r.risk_spent <= alpha + 1e-12
            assert r.n_invalid_plans == 0 and r.n_gate_refusals == 0
            assert not r.stranded
