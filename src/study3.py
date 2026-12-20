"""Amendment 7 and docs/preregistration_3.md: the fleet monitor with the incident response, its development record
(notebook 14, development sites) and the stress-3 test (notebook 15, fresh sites)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, Tuple

import pandas as pd

import monitor
import study2

# the three monitors compared in the test: none (monitor only), the audit response of amendment 6, and the full
# response of amendment 7 (audit response plus the incident response)
VARIANTS: Dict[str, dict] = {
    "open": {"respond": False},
    "audit": {"respond": True},
    "full": {"respond": True, "incident_response": True},
}
# development variants of amendment 7, flown on development sites only
DEV_VARIANTS: Dict[str, dict] = {
    **VARIANTS,
    "full-restart": {"respond": True, "incident_response": True, "incident_restart": True},
    "full-global": {"respond": True, "incident_response": True, "incident_mode": "global"},
    "full-change-by-type": {"respond": True, "incident_response": True, "change_mode": "type"},
    "incident-only": {"respond": True, "incident_response": True, "audit_tests": False},
}
SHOW = ["alpha", "condition", "variant", "fper", "safe_value", "first_response_epoch", "responses", "fper_after",
        "fper_after_upper", "value_after"]


def run_stress(variants: Dict[str, dict], bounds: Dict[str, float], out_dir: Path, n: int, namespace: str,
               processes: int, worlds=study2.STRESS2, alphas=study2.STRESS2_ALPHAS,
               log=print, audit_share: float = 0.0) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, list]]:
    """Every world x budget x variant as one monitored sequence of n missions (SightBound, attacker A1); audit_share
    0 keeps the audit of amendment 6 (amendment 8 flies a thinner one)."""
    rows, eps, looks_all = [], [], {}
    t0 = time.time()
    for a in alphas:
        for name, st, ms in worlds:
            for vname, kw in variants.items():
                kw = dict(kw)
                respond = kw.pop("respond")
                m, au, looks = monitor.run_sequence(name, "SB", "A1", a, bounds, st, ms, respond, out_dir, n=n,
                                                    namespace=namespace, processes=processes,
                                                    audit_share=audit_share, **kw)
                rows.append({"alpha": a, "variant": vname, **monitor.summarise(name, respond, a, m, looks)})
                looks_all[f"{name}|{a}|{vname}"] = looks
                acted = {lk["epoch"]: lk.get("acted", "") for lk in looks}
                g = m.groupby("epoch").agg(missions=("failed", "size"), failures=("failed", "sum"),
                                           safe_value=("safe_weight", "mean")).reset_index()
                for _, r in g.iterrows():
                    e = int(r.epoch)
                    eps.append({"condition": name, "alpha": a, "variant": vname, "epoch": e,
                                "missions": int(r.missions), "failures": int(r.failures),
                                "fper": r.failures / r.missions, "safe_value": r.safe_value,
                                "acted": acted.get(e, "")})
        log(f"budget {a} done, {time.time() - t0:.0f} s")
    return pd.DataFrame(rows), pd.DataFrame(eps), looks_all


def _cp_lower(x: int, n: int, level: float = 0.05) -> float:
    from scipy.stats import beta
    return 0.0 if x <= 0 else float(beta.ppf(level, x, n - x + 1))


def d7_criteria(summary: pd.DataFrame, variant: str = "full") -> Dict[str, object]:
    """docs/preregistration_3.md, D7: (i) nothing fires in the world without stress; (ii) in every world whose open
    failure rate has a 95% lower limit above the budget, the response acts within the run; (iii) in every run whose
    response acted, the 95% upper limit of the failure rate after the first response is at or below the budget."""
    out: Dict[str, object] = {"variant": variant}
    s = summary.copy()
    op = s[s.variant == "open"].set_index(["condition", "alpha"])
    rs = s[s.variant == variant].set_index(["condition", "alpha"])
    none_op = op.loc[op.index.get_level_values(0) == "none"]
    none_rs = rs.loc[rs.index.get_level_values(0) == "none"]
    out["i_nothing_fires_without_stress"] = bool(
        none_op["first_alarm_epoch"].isna().all() and none_op["first_incident_alarm_epoch"].isna().all()
        and none_rs["first_alarm_epoch"].isna().all() and none_rs["first_response_epoch"].isna().all())
    viol, acted = [], []
    for (c, a), r in op.iterrows():
        x = int(round(r.fper * r.missions))
        if _cp_lower(x, int(r.missions)) > a:
            viol.append(f"{c}@{a}")
            acted.append(bool(pd.notna(rs.loc[(c, a), "first_response_epoch"])))
    out["violations"] = viol
    out["ii_response_acts_in_every_violation"] = bool(all(acted))
    out["ii_not_acted"] = [v for v, ok in zip(viol, acted) if not ok]
    if "missions_after" not in rs:
        rs = rs.assign(missions_after=0, fper_after_upper=float("nan"))
    done = rs[rs["first_response_epoch"].notna() & (rs["missions_after"] > 0)]
    out["iii_after_response_within_budget"] = bool(
        (done["fper_after_upper"] <= done.index.get_level_values(1) + 1e-12).all())
    out["iii_runs"] = [f"{c}@{a}: {r.fper_after_upper:.4f}" for (c, a), r in done.iterrows()]
    return out


def compare_table(summary: pd.DataFrame) -> pd.DataFrame:
    """Whole-run failure rate and safe value of the three monitors side by side, per world and budget."""
    w = summary.pivot_table(index=["alpha", "condition"], columns="variant", values=["fper", "safe_value"])
    w.columns = [f"{a}_{b}" for a, b in w.columns]
    return w.reset_index()
