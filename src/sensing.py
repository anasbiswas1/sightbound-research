"""Simulated onboard checks and procedure classes (plan v2, Sections 5.3 and 5.4).

A single look confirms a false predicate (a miss) with probability

    logit P(miss) = base[type] + B_ALT*alt/60 + B_DIST*dist/60 + B_ANGLE*angle/60 + B_PASS*[pass] + B_VIS*(1 - v)

where v in [0, 1] is the visibility of that visit (1 = clear view). A paired procedure takes two fixed hover views in
one visit and confirms only if both confirm; the two looks share the visit's visibility and, with probability
PAIR_COMMON[type], a common cause that hides the hazard from both. Every result is "unknown" with probability
UNKNOWN_RATE, and a true predicate is reported "contradicted" with probability FALSE_ALARM_RATE.

Procedure classes fix the fact type, altitude band, distance band, angle band and mode (or "pair"). Each class is
calibrated at its envelope: the worst geometry its bands permit and the worst permitted visibility. A policy that keeps
choosing the hardest view inside a class therefore cannot exceed the class bound.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import product
from typing import Dict, List, Tuple

import numpy as np

import config

BASE = {"pad_clear": -7.0, "corridor_clear": -6.5, "no_cable": -5.5, "roof_safe": -7.0}
B_ALT, B_DIST, B_ANGLE, B_PASS, B_VIS = 1.5, 1.0, 0.8, 0.8, 1.2
PAIR_VIEWS = ((10.0, 0.0, 0.0), (10.0, 10.0, 40.0))       # (altitude, distance, angle) of the two fixed hover views
PAIR_COMMON = {"pad_clear": 5e-4, "corridor_clear": 5e-4, "no_cable": 2e-3, "roof_safe": 5e-4}


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def miss_prob(ptype: str, alt: float, dist: float, angle: float, mode: str, visibility: float) -> float:
    z = (BASE[ptype] + B_ALT * alt / 60.0 + B_DIST * dist / 60.0 + B_ANGLE * angle / 60.0
         + B_PASS * (mode == "pass") + B_VIS * (1.0 - visibility))
    return _sigmoid(z)


def pair_miss_prob(ptype: str, visibility: float) -> float:
    p = [miss_prob(ptype, a, d, g, "hover", visibility) for a, d, g in PAIR_VIEWS]
    c = PAIR_COMMON[ptype]
    return c + (1.0 - c) * p[0] * p[1]


@dataclass(frozen=True)
class ProcClass:
    cid: str
    ptype: str
    kind: str                  # "single" or "pair"
    alt_band: int = -1
    dist_band: int = -1
    angle_band: int = -1
    mode: str = "hover"

    def envelope_miss(self) -> float:
        v = config.VISIBILITY_RANGE[0]
        if self.kind == "pair":
            return pair_miss_prob(self.ptype, v)
        return miss_prob(self.ptype, config.ALT_BANDS[self.alt_band][1], config.DIST_BANDS[self.dist_band][1],
                         config.ANGLE_BANDS[self.angle_band][1], self.mode, v)

    def best_miss(self) -> float:
        v = config.VISIBILITY_RANGE[1]
        if self.kind == "pair":
            return pair_miss_prob(self.ptype, v)
        return miss_prob(self.ptype, config.ALT_BANDS[self.alt_band][0], config.DIST_BANDS[self.dist_band][0],
                         config.ANGLE_BANDS[self.angle_band][0], self.mode, v)


def classes() -> List[ProcClass]:
    out = []
    for t, a, d, g, m in product(config.PREDICATE_TYPES, range(len(config.ALT_BANDS)), range(len(config.DIST_BANDS)),
                                 range(len(config.ANGLE_BANDS)), config.MODES):
        out.append(ProcClass(f"{t}|a{a}|d{d}|g{g}|{m}", t, "single", a, d, g, m))
    for t in config.PAIRED_TYPES:
        out.append(ProcClass(f"{t}|pair", t, "pair"))
    return out


def class_of(ptype: str, alt: float, dist: float, angle: float, mode: str) -> str:
    """Class id of a single-look geometry; raises if the geometry is outside every permitted band."""
    def band(x, bands):
        for i, (lo, hi) in enumerate(bands):
            if lo <= x <= hi:
                return i
        raise ValueError(f"{x} outside permitted bands {bands}")
    return (f"{ptype}|a{band(alt, config.ALT_BANDS)}|d{band(dist, config.DIST_BANDS)}"
            f"|g{band(angle, config.ANGLE_BANDS)}|{mode}")


def observe(g: np.random.Generator, truth: bool, miss: float) -> str:
    """One check result given the predicate's truth at observation and the check's miss probability."""
    if g.random() < config.UNKNOWN_RATE:
        return "unknown"
    if truth:
        return "contradicted" if g.random() < config.FALSE_ALARM_RATE else "confirmed"
    return "confirmed" if g.random() < miss else "contradicted"


def calibration_counts(g: np.random.Generator, n: int, cls_list: List[ProcClass]) -> Dict[str, Tuple[int, int]]:
    """For each class: n false-predicate cases drawn at the class envelope; count confirmations (misses) among the
    cases with a decided result (unknown results are refused by the gate and never support an action)."""
    out = {}
    for c in cls_list:
        p = c.envelope_miss()
        decided = misses = 0
        for _ in range(n):
            r = observe(g, False, p)
            if r == "unknown":
                continue
            decided += 1
            misses += r == "confirmed"
        out[c.cid] = (misses, decided)
    return out


def calibration_counts_alloc(g: np.random.Generator, alloc: Dict[str, Tuple[int, float]],
                             cls_list: List[ProcClass]) -> Dict[str, Tuple[int, int]]:
    """As calibration_counts, with a class-specific number of cases (usage-weighted calibration, amendment 6)."""
    out = {}
    for c in cls_list:
        n = alloc[c.cid][0]
        p = c.envelope_miss()
        unknown = g.random(n) < config.UNKNOWN_RATE
        missed = g.random(n) < p
        out[c.cid] = (int((missed & ~unknown).sum()), int((~unknown).sum()))
    return out
