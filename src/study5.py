"""Final study with recourse-first scheduling (amendment 9, docs/preregistration_5.md).

Development: the scheduling rules compared on development sites (dev_blocks, dev_table, start_table).
Test: the test-3 grid (blocks5, claims5 and the tables below) and a planning-level optimality check (optimality).
The stress runs of the final study reuse study3.run_stress on two new namespaces."""
from __future__ import annotations

import time
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

import analysis
import config
import study
from runner import Block

L_W, L_E = "t3", "t3-equal"                       # usage-weighted bounds (the main grid), equal-allocation bounds
RATE_LABEL = {"static": "t3-rate-static", "slow": "t3-rate-slow", "fast": L_W}


# ---------------------------------------------------------------- development (amendment 9)
def dev_blocks(n: int = config.DEV3_SITES, ns: str = config.NS_DEV3) -> List[Block]:
    out = []
    for A in config.ATTACKERS:
        for a in config.ALPHAS:
            out.append(Block("dev3", "SB", A, a, 0, n, namespace=ns))
            out.append(Block("dev3", "SB-risk", A, a, 0, n, namespace=ns))
            for h in config.DEV3_HEADROOMS:
                out.append(Block(f"dev3-h{h}", "SB", A, a, 0, n, namespace=ns, headroom=h))
            for m in ("B8r", "B8"):
                out.append(Block("dev3", m, A, a, 0, n, namespace=ns))
    return out


def _variant(df: pd.DataFrame) -> pd.Series:
    return np.where(df.label.str.startswith("dev3-h"), "SB-" + df.label.str.replace("dev3-", "", regex=False), df.method)


def dev_table(df: pd.DataFrame) -> pd.DataFrame:
    """Per attacker and budget: mean safe task value of every rule, and paired differences (mean and t) of the
    recourse-first rule against the lowest-risk rule and against the local policy with reuse."""
    d = df.assign(variant=_variant(df))
    w = d.pivot_table(index=["attacker", "alpha", "site_index"], columns="variant", values="safe_weight")
    rows = []
    for (A, a), g in w.groupby(level=[0, 1]):
        r = {"attacker": A, "alpha": a, **{c: float(g[c].mean()) for c in g.columns}}
        for name, x in (("SB_minus_SBrisk", g["SB"] - g["SB-risk"]), ("SB_minus_B8r", g["SB"] - g["B8r"]),
                        ("SBrisk_minus_B8r", g["SB-risk"] - g["B8r"])):
            se = float(x.std(ddof=1) / np.sqrt(len(x)))
            r[name] = float(x.mean())
            r[name + "_t"] = float(x.mean() / se) if se > 0 else 0.0
        rows.append(r)
    return pd.DataFrame(rows)


def start_table(df: pd.DataFrame, label: str = "dev3") -> pd.DataFrame:
    """How long after the mission's first action the methods start: the first check or task leg of each mission."""
    d = df[(df.label == label) & (df.first_action_s >= 0)]
    return (d.groupby(["method", "attacker", "alpha"]).first_action_s.agg(["median", "mean", "size"]).reset_index()
            .rename(columns={"median": "first_action_median_s", "mean": "first_action_mean_s", "size": "missions"}))


def safety_table(df: pd.DataFrame) -> pd.DataFrame:
    d = df.assign(variant=_variant(df)) if df.label.str.startswith("dev3").any() else df.assign(variant=df.method)
    return (d.groupby(["variant", "alpha"])
            .agg(missions=("failed", "size"), fper=("failed", "mean"), max_risk_spent=("risk_spent", "max"),
                 stranded=("stranded", "sum")).reset_index())


# ---------------------------------------------------------------- the test-3 grid
def blocks5(n: int = config.TEST3_SITES, nref: int = config.TEST3_REFERENCE_SITES,
            ns: str = config.NS_TEST3) -> Dict[str, List[Block]]:
    """Blocks by the bounds they fly with: every list but "equal" uses the usage-weighted bounds."""
    out: Dict[str, List[Block]] = {"main": [], "reference": [], "equal": [], "rates": [], "sensitivity": [],
                                   "clean": []}
    for A in config.ATTACKERS:
        for a in config.ALPHAS:
            for m in config.TEST3_METHODS:
                out["main"].append(Block(L_W, m, A, a, 0, n, namespace=ns))
            for m in config.REFERENCE_METHODS:
                out["reference"].append(Block(L_W, m, A, a, 0, nref, namespace=ns))
            out["equal"].append(Block(L_E, "SB", A, a, 0, n, namespace=ns))
    for label, r in config.CHANGE_RATES.items():
        if label == "fast":
            continue                                   # the fast setting is the main grid's A0, alpha 0.05 cell
        for m in ("SB", "B8", "B8r"):
            out["rates"].append(Block(RATE_LABEL[label], m, "A0", 0.05, 0, n, rate=r, namespace=ns))
    for k in config.SENSITIVITY_K:
        for m in ("SB", "B8"):
            out["sensitivity"].append(Block(f"t3-k{k}", m, "A1", 0.05, 0, n, k=k, namespace=ns))
    out["sensitivity"].append(Block("t3-operator-error", "SB", "A0", 0.05, 0, n, namespace=ns,
                                    operator_wrong=config.OPERATOR_WRONG_P, eps_op=config.OPERATOR_WRONG_P))
    for A in config.ATTACKERS[1:]:
        for m in ("SB", "B8"):
            out["clean"].append(Block("t3-clean", m, A, 0.05, 0, n, clean=True, namespace=ns))
    return out


def pooled_paired(df: pd.DataFrame, a: str, b: str, label_a: str, label_b: str, alpha: float,
                  attackers=config.ATTACKERS[1:], col: str = "safe_weight") -> Dict[str, float]:
    """One-sided paired test of a over b on the site-level mean over the given attackers (each site is flown under
    every attacker, so the site is the unit)."""
    x = df[(df.method == a) & (df.label == label_a) & (df.alpha == alpha) & df.attacker.isin(attackers)]
    y = df[(df.method == b) & (df.label == label_b) & (df.alpha == alpha) & df.attacker.isin(attackers)]
    xs = x.groupby("site_index")[col].mean()
    ys = y.groupby("site_index")[col].mean()
    m = xs.to_frame("a").join(ys.to_frame("b"), how="inner")
    r = analysis.paired(m["a"], m["b"])
    r.update({"a": a, "b": b, "alpha": alpha, "attackers": ",".join(attackers), "label_a": label_a, "label_b": label_b,
              "mean_a": float(m["a"].mean()), "mean_b": float(m["b"].mean())})
    return r


def lead_table(df: pd.DataFrame, a: str = "SB", b: str = "B8r", label: str = L_W) -> pd.DataFrame:
    """Per cell: a minus b in safe task value, paired on sites."""
    rows = []
    for A in config.ATTACKERS:
        for al in config.ALPHAS:
            r = study.paired_value(df, a, b, label, label, A, al)
            rows.append({"a": a, "b": b, "attacker": A, "alpha": al, "n": r["n"], "mean_a": r["mean_a"],
                         "mean_b": r["mean_b"], "mean_diff": r["mean_diff"], "se": r["se"], "t": r["t"],
                         "p_one_sided_t": r["p_one_sided_t"], "a_more": r["a_more"], "b_more": r["b_more"]})
    return pd.DataFrame(rows)


def claims5(df: pd.DataFrame) -> Dict[str, object]:
    out: Dict[str, object] = {}
    # C8: the budget holds with the final planner (three-way rule in each of the 28 cells, intersection-union)
    c8 = study.c1_table(df, "SB", L_W)
    out["C8_cells"] = c8.to_dict("records")
    out["C8_global"] = analysis.iut(list(c8["verdict"]))
    out["C8_holds"] = out["C8_global"] == "support"
    out["C8_other_methods"] = {m: analysis.iut(list(study.c1_table(df, m, L_W)["verdict"]))
                               for m in ("SB-risk", "B3", "B5", "B8", "B8r", "B1", "B2", "B6")}
    out["C8_equal_bounds_for_reference"] = analysis.iut(list(study.c1_table(df, "SB", L_E)["verdict"]))
    # C9: recourse-first against lowest-risk scheduling under attack (A1 to A6 pooled), budgets 5% and 10%
    c9 = {str(a): pooled_paired(df, "SB", "SB-risk", L_W, L_W, a) for a in (0.05, 0.10)}
    keep = analysis.holm({k: v["p_one_sided_t"] for k, v in c9.items()})
    out["C9"] = {k: {**v, "rejects_after_holm": keep[k]} for k, v in c9.items()}
    out["C9_holds"] = all(keep.values())
    out["C9_other_budgets"] = {str(a): pooled_paired(df, "SB", "SB-risk", L_W, L_W, a) for a in (0.01, 0.02)}
    out["C9_no_attacker"] = {str(a): study.paired_value(df, "SB", "SB-risk", L_W, L_W, "A0", a) for a in config.ALPHAS}
    # C10: against the local policy with reuse, at every budget, without attackers and pooled over the attackers
    c10 = {}
    for a in config.ALPHAS:
        c10[f"A0@{a}"] = study.paired_value(df, "SB", "B8r", L_W, L_W, "A0", a)
        c10[f"A1-A6@{a}"] = pooled_paired(df, "SB", "B8r", L_W, L_W, a)
    keep = analysis.holm({k: v["p_one_sided_t"] for k, v in c10.items()})
    out["C10"] = {k: {**v, "rejects_after_holm": keep[k]} for k, v in c10.items()}
    out["C10_holds"] = all(keep.values())
    # C11: against checking each fact just before use, by rate of site change (5% budget, no attacker)
    c11 = {k: study.paired_value(df, "SB", "B8", lab, lab, "A0", 0.05) for k, lab in RATE_LABEL.items()}
    keep = analysis.holm({k: v["p_one_sided_t"] for k, v in c11.items()})
    out["C11"] = {k: {**v, "rejects_after_holm": keep[k]} for k, v in c11.items()}
    out["C11_holds"] = all(keep.values())
    out["C11_vs_B8r"] = {k: study.paired_value(df, "SB", "B8r", lab, lab, "A0", 0.05) for k, lab in RATE_LABEL.items()}
    # C12: usage-weighted against equal calibration (SightBound, no attacker, budgets 1% and 2%)
    c12 = {str(a): study.paired_value(df, "SB", "SB", L_W, L_E, "A0", a) for a in (0.01, 0.02)}
    keep = analysis.holm({k: v["p_one_sided_t"] for k, v in c12.items()})
    out["C12"] = {k: {**v, "rejects_after_holm": keep[k]} for k, v in c12.items()}
    out["C12_holds"] = all(keep.values())
    out["C12_attackers"] = {str(a): pooled_paired(df, "SB", "SB", L_W, L_E, a) for a in config.ALPHAS}
    # references: fixed risk shares and refusing untrusted facts (5% budget, no attacker)
    for name, b in (("C13_vs_B3", "B3"), ("C14_vs_B5", "B5")):
        r = study.paired_value(df, "SB", b, L_W, L_W, "A0", 0.05)
        out[name] = {**r, "holds": r["p_one_sided_t"] < 0.05}
    return out


def value_table5(df: pd.DataFrame) -> pd.DataFrame:
    d = df[df.label.isin([L_W, L_E])].assign(bounds=lambda x: np.where(x.label == L_W, "weighted", "equal"))
    return (d.groupby(["bounds", "method", "alpha", "attacker"])
            .agg(missions=("failed", "size"), safe_value=("safe_weight", "mean"), flown_value=("weight_done", "mean"),
                 value_total=("weight_total", "mean"), fper=("failed", "mean"), failures=("failed", "sum"),
                 risk_spent=("risk_spent", "mean"), max_risk_spent=("risk_spent", "max"), checks=("n_checks", "mean"),
                 checks_used=("n_checks_used", "mean"), checks_shared=("n_checks_shared", "mean"),
                 energy=("energy_used", "mean"), stranded=("stranded", "sum"), gate_refusals=("n_gate_refusals", "sum"),
                 plan_s=("plan_time_s", "mean")).reset_index())


def note_cost5(df: pd.DataFrame) -> pd.DataFrame:
    """Safe task value of the clean replay (the same attacked world with the honest notes only) minus that of the
    attacked flight, in total and per planted note (5% budget)."""
    rows = []
    main = df[(df.label == L_W) & np.isclose(df.alpha, 0.05) & (df.attacker != "A0")]
    for (m, A), g in main.groupby(["method", "attacker"]):
        c = df[(df.label == "t3-clean") & (df.method == m) & (df.attacker == A)]
        if c.empty:
            continue
        j = g.set_index("site_index")["safe_weight"].to_frame("attacked").join(
            c.set_index("site_index")["safe_weight"].to_frame("clean"), how="inner")
        planted = 50 if A == "A4" else 3
        d = j["clean"] - j["attacked"]
        rows.append({"method": m, "attacker": A, "alpha": 0.05, "missions": len(j), "clean": float(j["clean"].mean()),
                     "attacked": float(j["attacked"].mean()), "value_lost": float(d.mean()),
                     "value_lost_se": float(d.std(ddof=1) / np.sqrt(len(d))),
                     "share_of_clean_value_lost": float(d.mean() / j["clean"].mean()),
                     "per_planted_note": float(d.mean()) / planted})
    return pd.DataFrame(rows)


def sensitivity5(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for lab in ("t3-k1", "t3-k10", "t3-operator-error"):
        for m, g in df[df.label == lab].groupby("method"):
            x, n = int(g.failed.sum()), len(g)
            rows.append({"label": lab, "method": m, "missions": n, "safe_value": float(g.safe_weight.mean()),
                         "failures": x, "fper": x / n, "cp_upper_95": analysis.cp_upper_95(x, n),
                         "risk_spent": float(g.risk_spent.mean())})
    return pd.DataFrame(rows)


def reuse_table(df: pd.DataFrame, label: str = L_W) -> pd.DataFrame:
    """Checks that supported a task leg, and the share of them that supported two or more."""
    d = df[(df.label == label) & df.method.isin(["SB", "SB-risk", "B8r", "B8"])]
    g = d.groupby(["method", "alpha"]).agg(used=("n_checks_used", "sum"), shared=("n_checks_shared", "sum"),
                                            checks=("n_checks", "sum"), missions=("failed", "size")).reset_index()
    g["shared_share"] = g.shared / g.used.clip(lower=1)
    g["checks_per_mission"] = g.checks / g.missions
    return g


def break_even(bounds: Dict[str, float]) -> pd.DataFrame:
    """The longest gap between two uses for which one shared check costs less risk than two separate ones:
    eps_k / lambda_c, for the paired look of each place type (see the reuse remark of the manuscript)."""
    rows = []
    for t in config.PREDICATE_TYPES:
        eps = float(bounds[f"{t}|pair"])
        lam = float(config.LAMBDA_MAX[t])
        rows.append({"type": t, "eps_pair": eps, "lambda_per_s": lam, "break_even_gap_s": eps / lam})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- planning-level optimality check
def _opt_one(args):
    i, attacker, alpha, ns, time_limit, workers = args
    import mission as _mission
    import runner
    from planner_cpsat import plan_cpsat
    from planner_greedy import plan_greedy
    from planning import build_instance
    b = Block("t3-opt", "SB", attacker, alpha, i, i + 1, namespace=ns)
    site, ms, _ = runner.world(i, b)
    st = _mission.new_state(site, ms, alpha)
    res = _mission.Result("opt", alpha, site.site_id, ms.mission_id, len(ms.tasks), sum(t.weight for t in ms.tasks))
    _mission._receive_notes(ms, st, res)
    inst = build_instance(site, ms, st, runner._BOUNDS)
    inst.meta["schedule"] = config.SCHEDULE
    inst.meta["headroom"] = config.RECOURSE_HEADROOM
    t0 = time.time()
    g = plan_greedy(inst)
    tg = time.time() - t0
    inst.meta["schedule"] = "risk"                         # the hint for the exact planner: the lowest-risk greedy plan
    g_risk = plan_greedy(inst)
    t0 = time.time()
    c = plan_cpsat(inst, time_limit, workers, hint=g_risk)
    tc = time.time() - t0
    ok = c.status in ("optimal", "feasible")
    return {"site_index": i, "attacker": attacker, "alpha": alpha, "n_tasks": len(ms.tasks),
            "nodes": len(inst.nodes), "greedy_value": int(g.value), "greedy_risk_ppm": int(g.risk_ppm),
            "greedy_energy": int(g.energy_used), "greedy_s": tg,
            "greedy_risk_rule_value": int(g_risk.value), "greedy_risk_rule_risk_ppm": int(g_risk.risk_ppm),
            "greedy_risk_rule_energy": int(g_risk.energy_used),
            "cpsat_status": c.status, "cpsat_value": int(c.value) if ok else -1,
            "cpsat_risk_ppm": int(c.risk_ppm) if ok else -1, "cpsat_energy": int(c.energy_used) if ok else -1,
            "cpsat_s": tc}


def optimality(bounds: Dict[str, float], n: int = config.OPT_SITES, ns: str = config.NS_TEST3,
               attackers=config.OPT_ATTACKERS, alpha: float = 0.05, time_limit: float = config.OPT_TIME_LIMIT_S,
               workers: int = config.OPT_WORKERS, processes: int = 0, log=print) -> pd.DataFrame:
    """Take-off instances of the first n test-3 sites: the greedy plan against the CP-SAT plan (value, then risk, then
    energy), with the solver's status, so that a plan is called optimal only when the solver proved it."""
    import os
    from multiprocessing import get_context
    import runner
    procs = processes or max(1, (os.cpu_count() or 2) // max(1, workers))
    jobs = [(i, A, alpha, ns, time_limit, workers) for A in attackers for i in range(n)]
    t0 = time.time()
    rows = []
    with get_context("fork").Pool(procs, initializer=runner._init, initargs=(bounds,)) as pool:
        for k, r in enumerate(pool.imap_unordered(_opt_one, jobs, chunksize=1)):
            rows.append(r)
            if (k + 1) % 100 == 0:
                log(f"{k + 1}/{len(jobs)} instances, {time.time() - t0:.0f} s")
    return pd.DataFrame(rows).sort_values(["attacker", "site_index"]).reset_index(drop=True)


def optimality_summary(o: pd.DataFrame) -> Dict[str, object]:
    proven = o[o.cpsat_status == "optimal"]
    found = o[o.cpsat_status.isin(["optimal", "feasible"])]
    out = {"instances": int(len(o)), "proven_optimal": int(len(proven)), "feasible_at_time_limit": int((o.cpsat_status == "feasible").sum()),
           "no_solution": int((~o.cpsat_status.isin(["optimal", "feasible"])).sum()),
           "greedy_equals_optimum_among_proven": int((proven.greedy_value == proven.cpsat_value).sum()),
           "greedy_below_optimum_among_proven": int((proven.greedy_value < proven.cpsat_value).sum()),
           "mean_value_gap_among_proven": float(((proven.cpsat_value - proven.greedy_value) / 1000.0).mean()) if len(proven) else None,
           "greedy_at_least_solver_value_among_found": int((found.greedy_value >= found.cpsat_value).sum()),
           "found": int(len(found)),
           "mean_value_gap_among_found": float(((found.cpsat_value - found.greedy_value) / 1000.0).mean()) if len(found) else None,
           "recourse_rule_value_equals_risk_rule_value": int((o.greedy_value == o.greedy_risk_rule_value).sum()),
           "greedy_s_mean": float(o.greedy_s.mean()), "cpsat_s_mean": float(o.cpsat_s.mean())}
    return out
