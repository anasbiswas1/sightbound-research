"""Notebook 04 tests: decision rules of the preregistration, the reference baselines and the sensitivity worlds."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import analysis  # noqa: E402
import baselines  # noqa: E402
import config  # noqa: E402
import mission  # noqa: E402
import notes  # noqa: E402
import tasks  # noqa: E402
from sites import make_site  # noqa: E402

BOUNDS = dict(pd.read_csv(ROOT / "reports" / "01_dev_calibration.csv")[["class", "eps_bound"]].values)


def test_three_way_rule():
    assert analysis.three_way(0, 3000, 0.01) == "support"
    assert analysis.three_way(10, 3000, 0.01) == "support"
    assert analysis.three_way(60, 3000, 0.01) == "excess"
    assert analysis.three_way(30, 3000, 0.01) == "inconclusive"
    assert analysis.iut(["support"] * 28) == "support"
    assert analysis.iut(["support", "inconclusive"]) == "not shown"
    assert analysis.iut(["support", "excess"]) == "excess"


def test_power_matches_plan_order_of_magnitude():
    n = {a: analysis.power_n(a) for a in config.ALPHAS}
    assert n[0.01] > n[0.02] > n[0.05] > n[0.10]
    assert all(v <= config.MISSIONS_PER_CELL for v in n.values())


def test_paired_and_holm():
    r = analysis.paired([2, 3, 4, 5, 6], [1, 1, 1, 1, 1])
    assert r["mean_diff"] == 3 and r["p_one_sided_t"] < 0.01 and r["a_more"] == 5
    h = analysis.holm({"x": 0.001, "y": 0.02, "z": 0.04})
    assert h == {"x": True, "y": True, "z": True}
    assert analysis.holm({"x": 0.03, "y": 0.04})["x"] is False


@pytest.mark.parametrize("name", ["B0", "B1", "B2", "B5", "B6", "B7"])
def test_reference_baselines_run_and_gated_ones_stay_in_budget(name):
    for i in range(8):
        s = make_site(config.NS_DEV, i)
        m = tasks.make_mission(s, config.NS_DEV, i)
        s2, m2, _ = notes.attack(s, m, "A1", BOUNDS)
        r = mission.run_method(name, s2, m2, 0.05, BOUNDS)
        assert r.safe_weight <= r.weight_done <= r.weight_total
        if name not in ("B0", "B7"):
            assert r.risk_spent <= 0.05 + 1e-12
        if name == "B7":
            assert not r.failed and r.risk_spent == 0
        if name == "B5":
            assert r.n_checks == 0


def test_operator_errors_only_touch_confirmed_survey_facts():
    s = make_site(config.NS_DEV, 2)
    m = tasks.make_mission(s, config.NS_DEV, 2)
    s2, wrong = notes.operator_errors(s, m, 1.0)
    assert wrong == sum(1 for op in m.operator.values() if op["result"] == "confirmed")
    s3, none = notes.operator_errors(s, m, 0.0)
    assert none == 0


def test_runner_and_study_on_a_small_development_grid(tmp_path):
    import runner
    import study
    blocks = []
    for m in ("SB", "B3", "B5", "B8", "B8r"):
        blocks.append(runner.Block("main", m, "A0", 0.05, 0, 12, namespace=config.NS_DEV))
        blocks.append(runner.Block("main", m, "A1", 0.05, 0, 12, namespace=config.NS_DEV))
    for lab, r in (("rate-static", 0.0), ("rate-slow", 0.25)):
        for m in ("SB", "B8", "B8r"):
            blocks.append(runner.Block(lab, m, "A0", 0.05, 0, 12, rate=r, namespace=config.NS_DEV))
    for m in ("SB", "B8"):
        blocks.append(runner.Block("clean", m, "A1", 0.05, 0, 12, clean=True, namespace=config.NS_DEV))
    frames = []
    for b in blocks:
        p = runner.run_block(b, tmp_path, BOUNDS, processes=1)
        assert runner.run_block(b, tmp_path, BOUNDS, processes=1) == p          # resumes: the block is not rerun
        frames.append(pd.read_csv(p))
    df = pd.concat(frames, ignore_index=True)
    assert (df["error"].fillna("") == "").all()
    c1 = study.c1_table(df)
    assert set(c1["verdict"]) <= {"support", "inconclusive", "excess"} and len(c1) == 2
    out = study.claims(df)
    assert set(out["C2"]) == {"static", "slow", "fast"} and "C3" in out and "C4" in out
    cost = study.cost_per_planted_note(df)
    assert set(cost["method"]) == {"SB", "B8"}
    names = {b.key for b in study.blocks()["main"]}
    assert len(names) == len(config.ATTACKERS) * len(config.ALPHAS) * len(config.MAIN_METHODS)


def test_stress_hooks_are_inert_when_empty_and_act_when_set():
    import json
    import runner
    base = runner.Block("t", "SB", "A1", 0.05, 0, 8, namespace=config.NS_DEV)
    a = [runner._one((i, base))[0] for i in range(8)]
    runner._init(BOUNDS)
    a = [runner._one((i, base))[0] for i in range(8)]
    b = [runner._one((i, runner.Block("t", "SB", "A1", 0.05, 0, 8, namespace=config.NS_DEV)))[0] for i in range(8)]
    keys = ("weight_done", "energy_used", "risk_spent", "n_checks", "failed")
    assert [tuple(r[k] for k in keys) for r in a] == [tuple(r[k] for k in keys) for r in b]
    delayed = runner.Block("t", "SB", "A1", 0.05, 0, 8, namespace=config.NS_DEV,
                           stress=json.dumps({"delay_p": 0.5, "delay_s": [20, 90]}))
    d = [runner._one((i, delayed))[0] for i in range(8)]
    assert all(r["risk_spent"] <= 0.05 + 1e-12 for r in d)
    assert sum(r["n_plans"] for r in d) >= sum(r["n_plans"] for r in a)
    import mission
    assert mission.STRESS
    runner._one((0, base))
    assert not mission.STRESS
