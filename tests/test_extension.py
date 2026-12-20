"""Tests for the extension study (amendment 6): usage-weighted calibration, the stronger stress worlds, the monitor."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import calibrate  # noqa: E402
import config  # noqa: E402
import mission  # noqa: E402
import monitor  # noqa: E402
import seeds  # noqa: E402
import sensing  # noqa: E402
import sites  # noqa: E402


def test_weighted_allocation_keeps_total_cases_and_delta():
    cls = sensing.classes()
    a = calibrate.weighted_allocation(cls)
    assert set(a) == {c.cid for c in cls}
    assert abs(sum(w for _, w in a.values()) - 1.0) < 1e-12
    assert sum(n for n, _ in a.values()) <= config.CAL_W_TOTAL_CASES
    assert sum(n for n, _ in a.values()) >= config.CAL_W_TOTAL_CASES - len(cls)
    pair = [c.cid for c in cls if c.kind == "pair"]
    assert all(a[p][0] == a[pair[0]][0] for p in pair) and a[pair[0]][0] > 50 * a[[c.cid for c in cls if c.kind != "pair"][0]][0]


def test_weighted_bounds_cover_the_envelope_of_paired_classes():
    cls = sensing.classes()
    a = calibrate.weighted_allocation(cls)
    counts = sensing.calibration_counts_alloc(seeds.rng(config.NS_FIXTURE, "wcal"), a, cls)
    b = calibrate.weighted_class_bounds(counts, a)
    for c in cls:
        if c.kind == "pair":
            assert c.envelope_miss() <= b[c.cid] < 4 * c.envelope_miss() + 1e-3


def test_no_stress_keys_leave_observation_unchanged():
    site = sites.make_site(config.NS_FIXTURE, 3)
    pid = sorted(site.predicates)[0]

    class M:
        mission_id = "m-test"

    class P:
        proc = "pair"
        cls = f"{site.predicates[pid].ptype}|pair"

        @staticmethod
        def miss(v):
            return 0.3
    mission.STRESS.clear()
    base = [mission._observe(site, M, pid, t, P, config.NS_FIXTURE) for t in range(0, 4000, 37)]
    mission.STRESS.update({"_state": "x"})                       # cache-key entry only: no effect on sensing
    again = [mission._observe(site, M, pid, t, P, config.NS_FIXTURE) for t in range(0, 4000, 37)]
    mission.STRESS.clear()
    assert base == again


def test_camouflage_raises_misses_only_on_targeted_unsafe_places():
    site = sites.make_site(config.NS_FIXTURE, 4)
    pid = sorted(site.predicates)[0]
    p = site.predicates[pid]
    p.initial, p.changes = False, []                             # unsafe for the whole mission

    class M:
        mission_id = "m-camo"

    class P:
        proc = "pair"
        cls = f"{p.ptype}|pair"

        @staticmethod
        def miss(v):
            return 0.0
    mission.STRESS.clear()
    mission.STRESS.update({"camo_q": 1.0, "targets": (pid,)})
    res = [mission._observe(site, M, pid, t, P, config.NS_FIXTURE) for t in range(0, 2000, 13)]
    assert all(r in ("confirmed", "unknown") for r in res) and res.count("confirmed") > 0.9 * len(res)
    mission.STRESS.update({"targets": ()})
    res = [mission._observe(site, M, pid, t, P, config.NS_FIXTURE) for t in range(0, 2000, 13)]
    assert "confirmed" not in res
    mission.STRESS.clear()


def test_check_aware_adversary_places_a_hazard_after_a_confirmed_check():
    site = sites.make_site(config.NS_FIXTURE, 5)
    pid = sorted(site.predicates)[0]
    p = site.predicates[pid]
    p.initial, p.changes = True, []

    class M:
        mission_id = "m-chase"

    class P:
        proc = "pair"
        cls = f"{p.ptype}|pair"

        @staticmethod
        def miss(v):
            return 0.0
    mission.STRESS.clear()
    mission.STRESS.update({"chase_q": 1.0})
    r = "unknown"
    t = 100
    while r != "confirmed":
        r = mission._observe(site, M, pid, t, P, config.NS_FIXTURE)
        t += 1
    t_obs = t - 1
    lo, hi = config.CHASE_DELAY_S
    assert p.state(t_obs) and not p.state(t_obs + hi + 1) and p.state(t_obs + hi + config.CHASE_STAY_S + 1)
    assert p.false_during(t_obs, t_obs + hi)
    mission.STRESS.clear()


def test_monitor_tests_and_bounds():
    assert monitor.poisson_tail(0, 1.0) == 1.0 and monitor.poisson_tail(1, 0.5) == 1.0
    assert monitor.poisson_tail(10, 0.5) < 1e-9
    from scipy.stats import binom
    for n, p, x in ((200, 0.01, 6), (50, 0.05, 7), (1000, 0.001, 4)):   # never below the binomial tail it bounds
        assert monitor.poisson_tail(x, n * p) >= binom.sf(x - 1, n, p)
    assert 0 < monitor.garwood_upper(0, 1000.0, 0.01) < 0.01
    au = pd.DataFrame({"class": ["pad_clear|pair"] * 40, "type": ["pad_clear"] * 40,
                       "result": ["confirmed"] * 8 + ["contradicted"] * 32, "true_at_obs": [False] * 40,
                       "false_within_h": [True] * 40, "h": [100] * 40})
    t = monitor.sensing_tests(au, {"pad_clear|pair": 0.001}, 0.001)[0]
    assert t["alarm"] and t["x"] == 8 and t["new"] > 0.2
    quiet = au.assign(result=["contradicted"] * 40)
    assert not monitor.sensing_tests(quiet, {"pad_clear|pair": 0.001}, 0.001)[0]["alarm"]
    assert monitor.change_tests(quiet.assign(true_at_obs=True), 1.0, 0.001) == []   # no confirmed record
    ch = au.assign(true_at_obs=True, result="confirmed")
    t = monitor.change_tests(ch, 1.0, 0.001)[0]
    assert t["alarm"] and t["new"] > 1.0
