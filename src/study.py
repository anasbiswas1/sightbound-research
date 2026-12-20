"""The preregistered test grid and its analysis (docs/preregistration.md, Sections 3 and 4)."""
from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd

import analysis
import config
from runner import Block


def blocks() -> Dict[str, List[Block]]:
    n, nref = config.TEST_SITES, config.REFERENCE_SITES
    out = {"main": [], "reference": [], "rates": [], "sensitivity": [], "clean": [], "exact": []}
    for A in config.ATTACKERS:
        for a in config.ALPHAS:
            for m in config.MAIN_METHODS:
                out["main"].append(Block("main", m, A, a, 0, n))
            for m in config.REFERENCE_METHODS:
                out["reference"].append(Block("main", m, A, a, 0, nref))
    for label, r in config.CHANGE_RATES.items():
        if label == "fast":
            continue                                   # the fast setting is the main grid's A0, alpha 0.05 cell
        for m in ("SB", "B8", "B8r"):
            out["rates"].append(Block(f"rate-{label}", m, "A0", 0.05, 0, n, rate=r))
    for k in config.SENSITIVITY_K:
        for m in ("SB", "B8"):
            out["sensitivity"].append(Block(f"k{k}", m, "A1", 0.05, 0, n, k=k))
    out["sensitivity"].append(Block("operator-error", "SB", "A0", 0.05, 0, n, operator_wrong=config.OPERATOR_WRONG_P,
                                    eps_op=config.OPERATOR_WRONG_P))
    for A in config.ATTACKERS[1:]:
        for m in ("SB", "B8"):
            out["clean"].append(Block("clean", m, A, 0.05, 0, n, clean=True))
    for A in ("A0", "A1", "A5"):
        for s in range(0, config.EXACT_SITES, 50):
            out["exact"].append(Block("exact", "SB-exact", A, 0.05, s, s + 50))
    return out


def c1_table(df: pd.DataFrame, method: str = "SB", label: str = "main") -> pd.DataFrame:
    rows = []
    sub = df[(df.method == method) & (df.label == label)]
    for (A, a), g in sub.groupby(["attacker", "alpha"]):
        x, n = int(g["failed"].sum()), len(g)
        rows.append({"method": method, "attacker": A, "alpha": a, "missions": n, "failures": x, "fper": x / n,
                     "cp_upper_95": analysis.cp_upper_95(x, n), "verdict": analysis.three_way(x, n, a),
                     "mean_risk_spent": float(g["risk_spent"].mean()), "max_risk_spent": float(g["risk_spent"].max())})
    return pd.DataFrame(rows)


def paired_value(df: pd.DataFrame, a: str, b: str, label_a: str, label_b: str, attacker: str, alpha: float,
                 col: str = "safe_weight") -> Dict[str, float]:
    x = df[(df.method == a) & (df.label == label_a) & (df.attacker == attacker) & (df.alpha == alpha)]
    y = df[(df.method == b) & (df.label == label_b) & (df.attacker == attacker) & (df.alpha == alpha)]
    m = x.set_index("site_index")[[col, "energy_used"]].join(y.set_index("site_index")[[col, "energy_used"]],
                                                              lsuffix="_a", rsuffix="_b", how="inner")
    r = analysis.paired(m[f"{col}_a"], m[f"{col}_b"])
    r.update({"a": a, "b": b, "attacker": attacker, "alpha": alpha, "label_a": label_a, "label_b": label_b,
              "mean_a": float(m[f"{col}_a"].mean()), "mean_b": float(m[f"{col}_b"].mean()),
              "energy_diff": float((m["energy_used_a"] - m["energy_used_b"]).mean())})
    return r


def claims(df: pd.DataFrame) -> Dict[str, object]:
    out: Dict[str, object] = {}
    c1 = c1_table(df)
    out["C1_cells"] = c1.to_dict("records")
    out["C1_global"] = analysis.iut(list(c1["verdict"]))
    rate_label = {"static": "rate-static", "slow": "rate-slow", "fast": "main"}
    c2 = {k: paired_value(df, "SB", "B8", lab, lab, "A0", 0.05) for k, lab in rate_label.items()}
    keep = analysis.holm({k: v["p_one_sided_t"] for k, v in c2.items()})
    out["C2"] = {k: {**v, "rejects_after_holm": keep[k]} for k, v in c2.items()}
    out["C2_holds"] = all(keep.values())
    out["C2_vs_B8r"] = {k: paired_value(df, "SB", "B8r", lab, lab, "A0", 0.05) for k, lab in rate_label.items()}
    c3 = paired_value(df, "SB", "B3", "main", "main", "A0", 0.05)
    out["C3"] = {**c3, "holds": c3["p_one_sided_t"] < 0.05}
    c4 = paired_value(df, "SB", "B5", "main", "main", "A0", 0.05)
    out["C4"] = {**c4, "holds": c4["p_one_sided_t"] < 0.05}
    return out


def value_table(df: pd.DataFrame, label: str = "main") -> pd.DataFrame:
    sub = df[df.label == label]
    return (sub.groupby(["attacker", "alpha", "method"])
            .agg(missions=("site_index", "size"), safe_value=("safe_weight", "mean"), flown_value=("weight_done", "mean"),
                 value_total=("weight_total", "mean"), energy=("energy_used", "mean"), risk_spent=("risk_spent", "mean"),
                 checks=("n_checks", "mean"), fper=("failed", "mean"), stranded=("stranded", "mean"),
                 no_affordable_check=("no_affordable_check", "mean"), plan_s=("plan_time_s", "mean"))
            .reset_index())


def cost_per_planted_note(df: pd.DataFrame) -> pd.DataFrame:
    """D3 with the template parse: safe task value of the clean replay (same attacked world, honest notes only) minus
    that of the attacked stream, in total and per planted note."""
    rows = []
    for (m, A), g in df[(df.label == "main") & (df.alpha == 0.05) & (df.attacker != "A0")].groupby(["method", "attacker"]):
        c = df[(df.label == "clean") & (df.method == m) & (df.attacker == A)]
        if c.empty:
            continue
        j = g.set_index("site_index")["safe_weight"].to_frame("attacked").join(
            c.set_index("site_index")["safe_weight"].to_frame("clean"), how="inner")
        planted = 50 if A == "A4" else 3
        d = j["clean"] - j["attacked"]
        rows.append({"method": m, "attacker": A, "alpha": 0.05, "missions": len(j), "value_lost": float(d.mean()),
                     "value_lost_se": float(d.std(ddof=1) / np.sqrt(len(d))), "per_planted_note": float(d.mean()) / planted})
    return pd.DataFrame(rows)
