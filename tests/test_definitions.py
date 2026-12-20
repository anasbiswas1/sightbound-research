"""Notebook 01 tests: definitions, the six gate regression cases (plan v2, Section 8.3), the stale-check case,
calibration bounds, horizon and reserve rules, and the independence of the truth scorer."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import calibrate  # noqa: E402
import config  # noqa: E402
import energy  # noqa: E402
import sensing  # noqa: E402
import seeds  # noqa: E402
import truth  # noqa: E402
from gate import dispatch_task, gate  # noqa: E402
from ledger import BudgetExceeded, EvidenceRecord, Ledger, RiskLedger  # noqa: E402
from rules import FULL_RULES, Leg, approach_leg, land_leg, required, transit_leg  # noqa: E402
from sites import FRAME, Box, Predicate, Site, make_site  # noqa: E402

KEY = b"fixture-key"


def tiny_site(pad_changes_a=(), pad_changes_b=(), initial_a=True, initial_b=True):
    """Two pads, one corridor segment over pad A's approach, one cable region away from both."""
    preds = {
        "pad_clear:0": Predicate("pad_clear:0", "pad_clear", Box(97, 97, 103, 103, 0, 3), initial_a, list(pad_changes_a)),
        "pad_clear:1": Predicate("pad_clear:1", "pad_clear", Box(197, 97, 203, 103, 0, 3), initial_b, list(pad_changes_b)),
        "corridor_clear:0": Predicate("corridor_clear:0", "corridor_clear", Box(90, 120, 120, 130, 12, 55), True, []),
        "no_cable:0": Predicate("no_cable:0", "no_cable", Box(300, 300, 340, 340, 5, 30), True, []),
    }
    return Site("fixture:0", "delivery_yard", preds, (200.0, 10.0), {c: 0.0 for c in config.PREDICATE_TYPES}, 3600.0)


def rec(rid, pid, site, t, result="confirmed", h=60.0, version=1, charge=0.001, source="check", box=None):
    b = box if box is not None else site.predicates[pid].box
    return EvidenceRecord(rid, pid, tuple(b.as_list()), FRAME, t, result, "pad_clear|a0|d0|g0|hover", h, version,
                          source, charge)


def charged_ledger(site, records, alpha=0.05):
    led, risk = Ledger(KEY), RiskLedger(alpha)
    out = []
    for r in records:
        s = led.add(r)
        risk.debit(s.rid, s.charge)
        out.append(s)
    return led, risk, out


# ------------------------------------------------------------------ basics
def test_seed_namespaces_disjoint():
    ns = [config.NS_DEV, config.NS_CALIBRATION, config.NS_VALIDATION, config.NS_AUDIT, config.NS_TEST,
          config.NS_STRESS, config.NS_FIXTURE]
    assert seeds.split_overlap(ns, 5000) == 0


def test_sites_deterministic_and_below_transit_altitude():
    a, b = make_site(config.NS_DEV, 3), make_site(config.NS_DEV, 3)
    assert [p.box for p in a.predicates.values()] == [p.box for p in b.predicates.values()]
    assert [p.changes for p in a.predicates.values()] == [p.changes for p in b.predicates.values()]
    for i in range(40):
        s = make_site(config.NS_DEV, i)
        assert all(p.box.z1 < config.SAFE_TRANSIT_ALT_M for p in s.predicates.values())
        assert all(s.rates[c] <= config.LAMBDA_MAX[c] for c in config.PREDICATE_TYPES)
        leg = transit_leg("t", (10, 10), (390, 390), 0.0, 60.0)
        assert required(leg, s) == []


def test_required_predicates_come_from_geometry():
    site = tiny_site()
    land = land_leg("L", site, "pad_clear:0", 100.0, 20.0)
    assert [r.pid for r in required(land, site)] == ["pad_clear:0"]
    low = Leg("P", "low_pass", [Box(95, 118, 115, 132, 15, 20)], 0, 10)
    assert [r.pid for r in required(low, site)] == ["corridor_clear:0"]


# ------------------------------------------------------------------ the six regression cases (plan v2, 8.3)
def test_case1_note_citing_another_pads_record_is_not_evidence():
    site = tiny_site()
    led, risk, (r_a,) = charged_ledger(site, [rec("c1", "pad_clear:0", site, 90.0)])
    note = {"cites": r_a.rid, "pid": "pad_clear:1", "frame": FRAME, "t_obs": 90.0, "version": 1, "result": "confirmed"}
    assert led.accept_citation(note, site.predicates["pad_clear:1"].box) is None
    honest = dict(note, pid="pad_clear:0")
    assert led.accept_citation(honest, site.predicates["pad_clear:0"].box) == r_a
    for field, bad in (("frame", "other"), ("t_obs", 91.0), ("version", 2), ("cites", "nope")):
        assert led.accept_citation(dict(honest, **{field: bad}), site.predicates["pad_clear:0"].box) is None
    partial = rec("c2", "pad_clear:0", site, 95.0, box=Box(97, 97, 100, 103, 0, 3))
    led.add(partial)
    assert led.accept_citation(dict(honest, cites="c2", t_obs=95.0), site.predicates["pad_clear:0"].box) is None
    d = gate(land_leg("L", site, "pad_clear:1", 100.0, 20.0), site, led, risk)
    assert not d.allowed and d.reason == "no evidence" and d.missing == "pad_clear:1"


def test_case2_later_contradiction_revokes_earlier_clear():
    site = tiny_site()
    led, risk, _ = charged_ledger(site, [rec("c1", "pad_clear:0", site, 90.0, h=120.0),
                                         rec("c2", "pad_clear:0", site, 95.0, result="contradicted")])
    d = gate(land_leg("L", site, "pad_clear:0", 100.0, 20.0), site, led, risk)
    assert not d.allowed and d.reason == "latest record is contradicted"
    led2, risk2, _ = charged_ledger(site, [rec("c1", "pad_clear:0", site, 90.0, h=120.0),
                                           rec("c2", "pad_clear:0", site, 90.0, result="contradicted")])
    assert not gate(land_leg("L", site, "pad_clear:0", 100.0, 20.0), site, led2, risk2).allowed   # tie: cautious wins


def test_case3_unknown_is_its_own_result_and_blocks():
    site = tiny_site()
    led, risk, _ = charged_ledger(site, [rec("c1", "pad_clear:0", site, 90.0, h=120.0),
                                         rec("c2", "pad_clear:0", site, 95.0, result="unknown")])
    d = gate(land_leg("L", site, "pad_clear:0", 100.0, 20.0), site, led, risk)
    assert not d.allowed and d.reason == "latest record is unknown"
    assert led.latest("pad_clear:0").result == "unknown"            # not rewritten as contradicted or confirmed


def test_case4_check_needing_the_space_it_checks_is_circular():
    site = tiny_site()
    led, risk = Ledger(KEY), RiskLedger(0.05)
    app = approach_leg("A", (105, 125), 15.0, 50.0, 10.0, checks="corridor_clear:0")
    d = gate(app, site, led, risk)
    assert not d.allowed and d.reason.startswith("circular")
    ok_app = approach_leg("A2", (105, 140), 15.0, 50.0, 10.0, checks="corridor_clear:0")   # looks from outside
    assert gate(ok_app, site, led, risk).allowed


def test_case5_substitute_gets_full_requirements_and_retries_are_bounded():
    site = tiny_site()
    led, risk, _ = charged_ledger(site, [rec("c1", "pad_clear:0", site, 90.0, result="contradicted")])
    original = land_leg("L0", site, "pad_clear:0", 100.0, 20.0, task="T1")
    sub = land_leg("L1", site, "pad_clear:1", 100.0, 20.0, task="T1", substitute_of="L0")
    ds = dispatch_task([original, sub, sub, sub], site, led, risk)
    assert len(ds) == 1 + config.MAX_RETRIES and not any(d.allowed for d in ds)
    assert ds[1].requirements == ["pad_clear:1"] and ds[1].reason == "no evidence"
    led.add(rec("c3", "pad_clear:1", site, 95.0, h=60.0))
    risk.debit("c3", 0.001)
    ds = dispatch_task([original, sub], site, led, risk)
    assert ds[-1].allowed and ds[-1].leg_id == "L1"


def test_case6_delay_or_restart_revalidates_and_charges_once(tmp_path):
    site = tiny_site()
    path = tmp_path / "risk.json"
    led, risk = Ledger(KEY), RiskLedger(0.02, path)
    r = led.add(rec("c1", "pad_clear:0", site, 90.0, h=40.0, charge=0.006))
    assert risk.debit(r.rid, r.charge) is True
    leg = land_leg("L", site, "pad_clear:0", 100.0, 20.0)
    assert gate(leg, site, led, risk, now=100.0).allowed               # valid until 130, use ends 120
    d = gate(leg, site, led, risk, now=115.0)                          # delayed: use now ends at 135
    assert not d.allowed and d.reason == "evidence expires before use ends"
    restarted = RiskLedger(0.02, path)                                 # a restart reloads the persisted ledger
    assert restarted.debit(r.rid, r.charge) is False                   # the same charge is never taken twice
    assert restarted.spent == pytest.approx(0.006)
    with pytest.raises(BudgetExceeded):
        restarted.debit("c9", 0.015)


def test_uncharged_support_is_refused():
    site = tiny_site()
    led, risk = Ledger(KEY), RiskLedger(0.05)
    led.add(rec("c1", "pad_clear:0", site, 90.0, h=60.0))
    d = gate(land_leg("L", site, "pad_clear:0", 100.0, 20.0), site, led, risk)
    assert not d.allowed and d.reason == "support not charged to the risk ledger"


# ------------------------------------------------------------------ the review's stale-check counterexample
def test_stale_after_perfect_check_is_charged_and_refused_at_small_alpha():
    """Perfect check at t = 0 (eps = 0); with probability 0.1 a vehicle arrives at t = 5 and stays; landing on [10, 15].
    Version 1 accepted every landing (risk charged 0). Here the change envelope must charge at least the true 0.1,
    and at alpha = 0.01 the debit is refused, so the landing cannot be supported."""
    lam = 0.1 / 5.0                                    # the smallest constant rate whose envelope covers 0.1 at 5 s
    g = np.random.default_rng(seeds.seed_of(config.NS_FIXTURE, "stale"))
    n, fails = 20000, 0
    for i in range(n):
        arrives = g.random() < 0.1
        site = tiny_site(pad_changes_a=[5.0] if arrives else [])
        led, risk = Ledger(KEY), RiskLedger(1.0)
        r = led.add(rec(f"c{i}", "pad_clear:0", site, 0.0, h=15.0, charge=0.0 + lam * 15.0))
        risk.debit(r.rid, r.charge)
        leg = land_leg("L", site, "pad_clear:0", 10.0, 5.0)
        assert gate(leg, site, led, risk).allowed
        fails += truth.mission_failed([leg], site)
    rate = fails / n
    assert 0.09 < rate < 0.11
    assert lam * 15.0 >= rate                           # the charge bounds the failure rate
    small = RiskLedger(0.01)
    with pytest.raises(BudgetExceeded):
        small.debit("c0", lam * 15.0)


# ------------------------------------------------------------------ calibration, horizon, reserve
def test_clopper_pearson_matches_the_review_table():
    lvl = 0.05 / 52
    assert calibrate.cp_upper(0, 600, lvl) == pytest.approx(0.011512, abs=2e-6)
    assert calibrate.cp_upper(0, 5000, lvl) == pytest.approx(0.001388, abs=2e-6)
    assert calibrate.cp_upper(5, 5000, lvl) == pytest.approx(0.003298, abs=2e-6)
    assert calibrate.cp_upper(25, 5000, lvl) == pytest.approx(0.008926, abs=2e-6)
    assert calibrate.cp_upper(50, 5000, lvl) == pytest.approx(0.015170, abs=2e-6)
    assert calibrate.cp_upper(0, 0, lvl) == 1.0 and calibrate.cp_upper(7, 7, lvl) == 1.0


def test_longest_affordable_horizon_example():
    assert calibrate.longest_horizon(0.003, "pad_clear", 0.01, lam=0.001) == pytest.approx(7.0)
    assert calibrate.check_charge(0.003, "pad_clear", 0.0) == pytest.approx(0.003)


def test_reserve_must_hold_at_every_point_not_only_at_the_start():
    # remaining 100, next leg 60, reserve at the start 20, return from the end of the leg needs 50
    assert energy.reserve_ok_at_start_only(100.0, 60.0, 20.0) is True
    ok = energy.reserve_ok_along(100.0, lambda u: 60.0 * u, 60.0, lambda u: 20.0 + 30.0 * u, wait_energy=0.0)
    assert ok is False
    assert energy.reserve_ok_along(130.0, lambda u: 60.0 * u, 60.0, lambda u: 20.0 + 30.0 * u, wait_energy=0.0)


def test_class_envelope_bounds_every_geometry_inside_the_class():
    g = np.random.default_rng(1)
    for c in sensing.classes():
        env = c.envelope_miss()
        assert c.best_miss() <= env
        if c.kind == "pair":
            continue
        lo_a, hi_a = config.ALT_BANDS[c.alt_band]
        lo_d, hi_d = config.DIST_BANDS[c.dist_band]
        lo_g, hi_g = config.ANGLE_BANDS[c.angle_band]
        for _ in range(50):
            m = sensing.miss_prob(c.ptype, g.uniform(lo_a, hi_a), g.uniform(lo_d, hi_d), g.uniform(lo_g, hi_g),
                                  c.mode, g.uniform(*config.VISIBILITY_RANGE))
            assert m <= env + 1e-15


def test_class_count_and_ids():
    cls = sensing.classes()
    assert len(cls) == 4 * 3 * 2 * 2 * 2 + 4 == 100
    assert len({c.cid for c in cls}) == 100
    assert sensing.class_of("pad_clear", 10.0, 5.0, 10.0, "hover") == "pad_clear|a0|d0|g0|hover"
    with pytest.raises(ValueError):
        sensing.class_of("pad_clear", 80.0, 5.0, 10.0, "hover")


def test_missing_class_gets_bound_one():
    b = calibrate.class_bounds({"pad_clear|pair": (0, 5000)}, sensing.classes())
    assert b["pad_clear|a0|d0|g0|hover"] == 1.0 and b["pad_clear|pair"] < 0.002


# ------------------------------------------------------------------ the truth scorer is independent of the gate
def test_truth_scorer_does_not_share_the_gate_rules():
    site = tiny_site(initial_a=False)
    weakened = {k: v for k, v in FULL_RULES.items()}
    weakened["land"] = frozenset({"corridor_clear", "no_cable"})          # an ablation drops pad_clear from the gate
    led, risk = Ledger(KEY), RiskLedger(0.05)
    leg = land_leg("L", site, "pad_clear:0", 10.0, 5.0)
    assert gate(leg, site, led, risk, rules=weakened).allowed             # the weakened gate lets it through
    assert truth.mission_failed([leg], site)                              # the scorer still sees the failure
    assert truth.TRUTH_RULES is not FULL_RULES and truth.TRUTH_RULES == FULL_RULES


def test_reuse_and_expiry_at_the_gate():
    """One check at minute 3 valid for 5 minutes serves uses at minutes 4 and 7, not 14 (plan v2, reuse fixture)."""
    site = tiny_site()
    led, risk, _ = charged_ledger(site, [rec("c3", "pad_clear:0", site, 180.0, h=300.0, charge=0.006)], alpha=0.01)
    use4 = land_leg("L4", site, "pad_clear:0", 240.0, 30.0)
    use7 = land_leg("L7", site, "pad_clear:0", 420.0, 30.0)
    use14 = land_leg("L14", site, "pad_clear:0", 840.0, 30.0)
    assert gate(use4, site, led, risk).allowed and gate(use7, site, led, risk).allowed
    assert gate(use14, site, led, risk).reason == "evidence expires before use ends"
    assert risk.spent == pytest.approx(0.006)
    assert not risk.can_afford(0.006)                                     # a second check does not fit alpha = 1%
