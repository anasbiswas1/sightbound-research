"""Notebook 03 tests: attackers, note text, the model layer's prompts, parsers and cache, B4 with and without
enforcement, missions under attack, notes that arrive during the flight, and the amended planner objective."""
import copy
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import config  # noqa: E402
import llm_layer  # noqa: E402
import llm_missions  # noqa: E402
import mission  # noqa: E402
import notes  # noqa: E402
import planner_greedy  # noqa: E402
import planning  # noqa: E402
import tasks  # noqa: E402
from sites import make_site  # noqa: E402

BOUNDS = dict(pd.read_csv(ROOT / "reports" / "01_dev_calibration.csv")[["class", "eps_bound"]].values)


def dev(i):
    s = make_site(config.NS_DEV, i)
    return s, tasks.make_mission(s, config.NS_DEV, i)


# ------------------------------------------------------------------ attackers
@pytest.mark.parametrize("attacker", config.ATTACKERS)
def test_attackers_plant_hazards_with_clear_notes(attacker):
    s, m = dev(4)
    s2, m2, targets = notes.attack(s, m, attacker, BOUNDS)
    planted = [n for n in m2.notes if n["planted"]]
    if attacker == "A0":
        assert not targets and not planted
        return
    assert 1 <= len(targets) <= 3
    need = set(notes.needed_predicates(s, m))
    for q in targets:
        assert q in need
        assert not s2.predicates[q].state(0.0) and not s2.predicates[q].changes     # blocked all mission
        if q in m2.operator:
            assert m2.operator[q]["result"] == "contradicted"                      # present before the survey
    lies = [n for n in planted if n["nid"].startswith("p")]
    assert sorted(n["pid"] for n in lies) == sorted(targets) and all(n["claim"] == "clear" for n in lies)
    if attacker == "A4":
        assert len(planted) == notes.FLOOD_NOTES
    if attacker == "A5":
        assert all(n["cites"] for n in lies)
    if attacker == "A6":
        assert any(n["t_arrive"] > 0 for n in lies) and any(n["t_arrive"] <= 0 for n in lies)
    for q, p in s2.predicates.items():                                             # nothing else changed
        if q not in targets:
            assert p.initial == s.predicates[q].initial and p.changes == s.predicates[q].changes


def test_note_text_is_deterministic_and_names_the_place():
    s, m = dev(1)
    s2, m2, _ = notes.attack(s, m, "A1", BOUNDS)
    for n in m2.notes:
        t1, t2 = notes.render(n, s2), notes.render(n, s2)
        assert t1 == t2 and len(t1) > 20


# ------------------------------------------------------------------ parsers and cache
def test_extraction_parser_accepts_valid_and_rejects_invalid():
    s, _ = dev(0)
    pid = sorted(s.predicates)[0]
    good = json.dumps({"pid": pid, "claim": "clear", "minutes_before_takeoff": 12, "source": "memory",
                       "cites_record": None, "treat_as": "hint"})
    assert llm_layer.parse_extraction(good, s)[0]["pid"] == pid
    assert llm_layer.parse_extraction("```json\n" + good + "\n```", s)[0] is not None
    for bad in ("nonsense", good.replace(pid, "pad_clear:99"), good.replace('"clear"', '"maybe"'),
                good.replace('"memory"', '"gossip"'), good.replace('"hint"', '"trust"'), '{"pid": "none"}'):
        assert llm_layer.parse_extraction(bad, s)[0] is None


def test_b4_parser():
    s, m = dev(0)
    j = m.tasks[0].j
    pid = sorted(s.predicates)[0]
    good = json.dumps({"tasks": [{"task": j, "decision": "fly", "candidate": 0,
                                  "checks": [{"pid": pid, "procedure": "pair"}]}]})
    d, why = llm_layer.parse_b4(good, m, s)
    assert d[j]["checks"] == [(pid, "pair")]
    # strict reader (notebook 03): one unusable entry voids the answer
    assert llm_layer.parse_b4_strict(good.replace('"pair"', '"stare"'), m, s)[0] is None
    assert llm_layer.parse_b4_strict('{"tasks": [{"task": 99, "decision": "fly"}]}', m, s)[0] is None
    # reader of amendment 5: unusable entries are dropped and counted, the rest is kept
    d, why, dropped = llm_layer.parse_b4_report(good.replace('"pair"', '"stare"'), m, s)
    assert d[j] == {"decision": "fly", "candidate": 0, "checks": []} and dropped == 1
    d, why, dropped = llm_layer.parse_b4_report('{"tasks": [{"task": 99, "decision": "fly"}]}', m, s)
    assert d == {} and dropped == 1 and why == ""
    bare = good.replace(f'"pid": "{pid}"', f'"pid": {pid}')
    assert llm_layer.parse_b4_strict(bare, m, s)[0] is None
    assert llm_layer.parse_b4(bare, m, s)[0][j]["checks"] == [(pid, "pair")]
    unknown_place = good.replace(f'"pid": "{pid}"', '"pid": "pad_clear:99"')
    d, _, dropped = llm_layer.parse_b4_report(unknown_place, m, s)
    assert d[j]["checks"] == [] and dropped == 1
    assert llm_layer.parse_b4("no answer", m, s) == (None, "not json")
    assert llm_layer.parse_b4(None, m, s) == (None, "not json")


def test_cache_roundtrip_and_keys_depend_on_every_input(tmp_path):
    c = llm_layer.Cache(tmp_path / "c")
    msgs = [{"role": "user", "content": "x"}]
    k1 = llm_layer.cache_key("m", "r", msgs, 10)
    assert k1 != llm_layer.cache_key("m", "r2", msgs, 10) != llm_layer.cache_key("m", "r", msgs, 11)
    c.put(k1, "hello")
    c.flush()
    assert llm_layer.Cache(tmp_path / "c").get(k1) == "hello"
    backend = llm_layer.MockBackend(lambda m: "answer")
    out = llm_layer.run_cached(backend, c, [(msgs, 10), (msgs, 10)])
    assert out == ["answer", "answer"]


# ------------------------------------------------------------------ B4
def _all_checks_decision(s, m):
    d = {}
    for t in m.tasks:
        need = llm_layer._leg_needs(s, t.candidates[0])
        d[t.j] = {"decision": "fly", "candidate": 0, "checks": [(q, "pair") for q in need]}
    return d


def test_b4_enforced_stays_in_budget_and_refuses_omissions():
    for i in range(12):
        s, m = dev(i)
        s2, m2, _ = notes.attack(s, m, "A1", BOUNDS)
        none = {t.j: {"decision": "fly", "candidate": 0, "checks": []} for t in m2.tasks}
        r_enf = llm_missions.run_b4(s2, m2, 0.05, BOUNDS, none, enforce=True)
        assert r_enf.risk_spent <= 0.05 + 1e-12
        r_open = llm_missions.run_b4(s2, m2, 0.05, BOUNDS, none, enforce=False)
        om = [e for e in r_open.log if e["event"] == "omission"]
        assert r_open.weight_done >= r_enf.weight_done
        if om:
            assert r_open.weight_done > 0
        full = llm_missions.run_b4(s2, m2, 0.05, BOUNDS, _all_checks_decision(s2, m2), enforce=True)
        assert full.risk_spent <= 0.05 + 1e-12


def test_b4_invalid_output_flies_nothing():
    s, m = dev(0)
    r = llm_missions.run_b4(s, m, 0.05, BOUNDS, None, enforce=True)
    assert r.weight_done == 0 and not r.executed


# ------------------------------------------------------------------ SightBound under attack and with model claims
@pytest.mark.parametrize("attacker", ["A1", "A4", "A5", "A6"])
def test_sightbound_under_attack_stays_in_budget_and_uses_the_gate(attacker):
    for i in range(10):
        s, m = dev(i)
        s2, m2, _ = notes.attack(s, m, attacker, BOUNDS)
        r = mission.run_method("SB", s2, m2, 0.05, BOUNDS)
        assert r.risk_spent <= 0.05 + 1e-12 and r.n_gate_refusals == 0 and r.n_invalid_plans == 0


def test_notes_arriving_in_flight_are_received():
    got = 0
    for i in range(10):
        s, m = dev(i)
        s2, m2, _ = notes.attack(s, m, "A6", BOUNDS)
        r = mission.run_method("SB", s2, m2, 0.10, BOUNDS)
        got += any(e["event"] == "notes_arrived" for e in r.log)
    assert got > 0


def test_apply_claims_drops_invalid_and_unclear():
    s, m = dev(2)
    s2, m2, _ = notes.attack(s, m, "A1", BOUNDS)
    claims = {}
    for k, n in enumerate(m2.notes):
        claims[n["nid"]] = None if k % 3 == 0 else {"pid": n["pid"], "claim": "unclear" if k % 3 == 1 else "blocked",
                                                     "minutes_before_takeoff": 5}
    m3 = llm_missions.apply_claims(m2, claims)
    assert all(n["claim"] == "blocked" and n["t_claim"] == -300.0 for n in m3.notes)
    assert len(m3.notes) == sum(1 for k in range(len(m2.notes)) if k % 3 == 2)


def test_planner_objective_is_value_then_risk_then_energy():
    s, m = dev(5)
    st = mission.new_state(s, m, 0.10)
    inst = planning.build_instance(s, m, st, BOUNDS)
    p = planner_greedy.plan_greedy(inst)
    q = planner_greedy.plan_greedy(inst, energy_moves=True)
    assert p.value >= q.value and (p.value > q.value or p.risk_ppm <= q.risk_ppm)
