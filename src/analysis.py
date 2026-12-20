"""Decision rules fixed in the preregistration (plan v2, Section 6; docs/preregistration.md).

three_way    C1 in one cell: "support" if the one-sided 95% Clopper-Pearson upper limit of the false-premise
             execution rate is at most alpha; "excess" if the one-sided exact binomial test rejects rate <= alpha at
             0.05; otherwise "inconclusive".
iut          the global safety claim: an intersection-union test, supported only if every cell shows support.
paired       a one-sided paired comparison of two methods on the same missions (site-level differences): mean,
             standard error, a one-sided t-test and an exact sign test.
holm         Holm's step-down adjustment within one family of hypotheses.
power_n      missions per cell for a given power when the true rate is a fraction of alpha (plan v2, Section 6).
"""
from __future__ import annotations

import math
from typing import Dict, List, Sequence

import numpy as np
from scipy.stats import beta, binom, t as student_t


def cp_upper_95(x: int, n: int) -> float:
    if n == 0:
        return 1.0
    if x >= n:
        return 1.0
    return float(beta.ppf(0.95, x + 1, n - x))


def three_way(x: int, n: int, alpha: float) -> str:
    if cp_upper_95(x, n) <= alpha:
        return "support"
    p_excess = float(binom.sf(x - 1, n, alpha))        # P(X >= x | rate = alpha)
    if p_excess < 0.05:
        return "excess"
    return "inconclusive"


def iut(verdicts: Sequence[str]) -> str:
    return "support" if verdicts and all(v == "support" for v in verdicts) else (
        "excess" if any(v == "excess" for v in verdicts) else "not shown")


def paired(a: Sequence[float], b: Sequence[float]) -> Dict[str, float]:
    d = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    n = len(d)
    mean = float(d.mean())
    se = float(d.std(ddof=1) / math.sqrt(n)) if n > 1 else float("nan")
    t = mean / se if se and se > 0 else (math.inf if mean > 0 else 0.0)
    p_t = float(student_t.sf(t, n - 1)) if np.isfinite(t) else (0.0 if mean > 0 else 1.0)
    pos, neg = int((d > 0).sum()), int((d < 0).sum())
    p_sign = float(binom.sf(pos - 1, pos + neg, 0.5)) if pos + neg > 0 else 1.0
    return {"n": n, "mean_diff": mean, "se": se, "t": float(t), "p_one_sided_t": p_t, "a_more": pos, "b_more": neg,
            "p_one_sided_sign": p_sign}


def holm(pvalues: Dict[str, float], level: float = 0.05) -> Dict[str, bool]:
    items = sorted(pvalues.items(), key=lambda kv: kv[1])
    m = len(items)
    out, stop = {}, False
    for i, (k, p) in enumerate(items):
        if stop or p > level / (m - i):
            stop = True
            out[k] = False
        else:
            out[k] = True
    return out


def power_n(alpha: float, true_fraction: float = 0.5, power: float = 0.8, sims: int = 0) -> int:
    """Smallest n at which the support rule holds with the given power when the true rate is true_fraction*alpha."""
    p = alpha * true_fraction
    lo, hi = 10, 200000
    while lo < hi:
        n = (lo + hi) // 2
        # largest x with support at this n
        xs = 0
        while cp_upper_95(xs + 1, n) <= alpha:
            xs += 1
        ok = binom.cdf(xs, n, p) >= power if cp_upper_95(0, n) <= alpha else False
        if ok:
            hi = n
        else:
            lo = n + 1
    return lo
