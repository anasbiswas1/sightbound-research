"""Extension study (amendment 6, docs/preregistration_2.md): the test-2 grid, claims C5 to C7 and the stress-2 runs."""
from __future__ import annotations

from typing import Dict, List

import pandas as pd

import analysis
import config
from runner import Block
from study import c1_table, paired_value

LABELS = {"uniform": "t2-uniform", "weighted": "t2-weighted"}
STRESS2 = [("none", {}, 1.0), ("degraded-x30", {}, 30.0), ("degraded-x100", {}, 100.0),
           ("degraded-x300", {}, 300.0), ("camo-0.1", {"camo_q": 0.1}, 1.0), ("camo-0.3", {"camo_q": 0.3}, 1.0),
           ("chase-0.05", {"chase_q": 0.05}, 1.0), ("chase-0.2", {"chase_q": 0.2}, 1.0)]
STRESS2_ALPHAS = (0.01, 0.05)


def blocks2(n: int = config.TEST2_SITES) -> List[Block]:
    return [Block(LABELS[b], m, A, a, 0, n, namespace=config.NS_TEST2)
            for b in ("uniform", "weighted") for A in config.ATTACKERS for a in config.ALPHAS
            for m in config.TEST2_METHODS]


def claims2(df: pd.DataFrame) -> Dict[str, object]:
    out: Dict[str, object] = {}
    c5 = {str(a): paired_value(df, "SB", "SB", LABELS["weighted"], LABELS["uniform"], "A0", a) for a in (0.01, 0.02)}
    keep = analysis.holm({k: v["p_one_sided_t"] for k, v in c5.items()})
    out["C5"] = {k: {**v, "rejects_after_holm": keep[k]} for k, v in c5.items()}
    out["C5_holds"] = all(keep.values())
    c6 = c1_table(df, "SB", LABELS["weighted"])
    out["C6_cells"] = c6.to_dict("records")
    out["C6_global"] = analysis.iut(list(c6["verdict"]))
    out["C6_holds"] = out["C6_global"] == "support" and not (c6["verdict"] == "excess").any()
    c7 = paired_value(df, "SB", "B8r", LABELS["weighted"], LABELS["weighted"], "A0", 0.01)
    out["C7"] = {**c7, "holds": c7["p_one_sided_t"] < 0.05}
    out["C6_uniform_for_reference"] = analysis.iut(list(c1_table(df, "SB", LABELS["uniform"])["verdict"]))
    return out


def value_table2(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["bounds"] = d["label"].map({v: k for k, v in LABELS.items()})
    return (d.groupby(["bounds", "method", "alpha", "attacker"])
             .agg(missions=("failed", "size"), safe_value=("safe_weight", "mean"), fper=("failed", "mean"),
                  risk_spent=("risk_spent", "mean"), checks=("n_checks", "mean"), energy=("energy_used", "mean"))
             .reset_index())


def d5_criteria(summary: pd.DataFrame) -> Dict[str, object]:
    """summary: one row per (alpha, condition, respond) from monitor.summarise, with columns fper, missions,
    first_alarm_epoch, first_incident_alarm_epoch, fper_after_upper."""
    out = {}
    if "missions_after" not in summary:
        summary = summary.assign(missions_after=0, fper_after_upper=float("nan"))
    none = summary[summary.condition == "none"]
    out["i_no_alarm_without_stress"] = bool(none["first_alarm_epoch"].isna().all()
                                            and none["first_incident_alarm_epoch"].isna().all())
    viol, detected = [], []
    for _, r in summary[~summary.respond].iterrows():
        x = int(round(r.fper * r.missions))
        lower = _cp_lower(x, int(r.missions))
        if lower > r.alpha:
            viol.append(f"{r.condition}@{r.alpha}")
            detected.append(not (pd.isna(r.first_alarm_epoch) and pd.isna(r.first_incident_alarm_epoch)))
    out["violations"] = viol
    out["ii_every_violation_raises_an_alarm"] = bool(all(detected))
    acted = summary[summary.respond & summary.first_alarm_epoch.notna() & (summary.missions_after > 0)]
    out["iii_after_response_within_budget"] = bool((acted.fper_after_upper <= acted.alpha + 1e-12).all())
    out["iii_runs"] = [f"{r.condition}@{r.alpha}: {r.fper_after_upper:.4f}" for _, r in acted.iterrows()]
    return out


def _cp_lower(x: int, n: int, level: float = 0.05) -> float:
    from scipy.stats import beta
    return 0.0 if x <= 0 else float(beta.ppf(level, x, n - x + 1))
