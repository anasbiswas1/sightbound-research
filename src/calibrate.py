"""Calibration bounds and risk charges (plan v2, Eqs. 4 to 6).

eps_k is the one-sided Clopper-Pearson upper limit at level delta/|K| for class k (Bonferroni over all classes, so all
bounds hold together with probability at least 1 - delta). A class without data gets 1. A check's charge adds the
change envelope over its declared horizon; an operator fact's charge adds the change envelope over its age at the end of
use. Charges are capped at 1.
"""
from __future__ import annotations

from typing import Dict, Tuple

from scipy.stats import beta

import config


def cp_upper(x: int, n: int, level: float) -> float:
    """One-sided upper limit: P(Binomial(n, p) <= x) = level. Returns 1 when n == 0 or every trial missed."""
    if n <= 0 or x >= n:
        return 1.0
    return float(beta.ppf(1.0 - level, x + 1, n - x))


def class_bounds(counts: Dict[str, Tuple[int, int]], all_classes, delta: float = config.DELTA) -> Dict[str, float]:
    K = len(all_classes)
    out = {}
    for c in all_classes:
        cid = c if isinstance(c, str) else c.cid
        x, n = counts.get(cid, (0, 0))
        out[cid] = cp_upper(x, n, delta / K)
    return out


def rho(ptype: str, horizon_s: float, scale: float = 1.0) -> float:
    """Change envelope A2: probability bound that a true predicate turns false within horizon_s seconds."""
    return min(1.0, config.LAMBDA_MAX[ptype] * scale * max(0.0, horizon_s))


def check_charge(eps_k: float, ptype: str, horizon_s: float) -> float:
    return min(1.0, eps_k + rho(ptype, horizon_s))


def operator_charge(ptype: str, age_at_end_of_use_s: float, eps_op: float = config.EPS_OPERATOR) -> float:
    return min(1.0, eps_op + rho(ptype, age_at_end_of_use_s))


def longest_horizon(eps_k: float, ptype: str, budget_left: float, lam: float = None) -> float:
    """Longest validity horizon a check can declare and still fit the remaining budget (0 if it cannot fit)."""
    room = budget_left - eps_k
    if room < 0:
        return 0.0
    return room / (config.LAMBDA_MAX[ptype] if lam is None else lam)
