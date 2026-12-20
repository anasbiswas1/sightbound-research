"""Synthetic 2.5D sites with time-varying ground truth (plan v2, Sections 4.1 and 7.1).

A predicate is a claim about one axis-aligned box of space: a pad is clear, a corridor segment has no obstruction above
its floor height, a region has no cable span, a roof can be descended to a given height. Each predicate has a true-state
timeline: piecewise constant, with changes drawn at the site's own rates (at or below the envelope in config.LAMBDA_MAX
for true-to-false changes). Corridors are split into segments, each its own predicate, so a check always covers one
whole predicate box.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

import config
from seeds import rng

FRAME = "site-enu-v1"          # the only coordinate frame records may use


@dataclass(frozen=True)
class Box:
    x0: float
    y0: float
    x1: float
    y1: float
    z0: float
    z1: float

    def intersects(self, o: "Box") -> bool:
        return (self.x0 < o.x1 and o.x0 < self.x1 and self.y0 < o.y1 and o.y0 < self.y1
                and self.z0 < o.z1 and o.z0 < self.z1)

    def contains(self, o: "Box") -> bool:
        return (self.x0 <= o.x0 and self.y0 <= o.y0 and self.x1 >= o.x1 and self.y1 >= o.y1
                and self.z0 <= o.z0 and self.z1 >= o.z1)

    def intersection(self, o: "Box") -> Optional["Box"]:
        if not self.intersects(o):
            return None
        return Box(max(self.x0, o.x0), max(self.y0, o.y0), min(self.x1, o.x1), min(self.y1, o.y1),
                   max(self.z0, o.z0), min(self.z1, o.z1))

    @property
    def centre(self) -> Tuple[float, float]:
        return ((self.x0 + self.x1) / 2.0, (self.y0 + self.y1) / 2.0)

    def as_list(self) -> List[float]:
        return [self.x0, self.y0, self.x1, self.y1, self.z0, self.z1]


@dataclass
class Predicate:
    pid: str
    ptype: str
    box: Box
    initial: bool                                   # True = the predicate holds (clear/safe) at t = 0
    changes: List[float] = field(default_factory=list)   # times at which the state flips, sorted

    def state(self, t: float) -> bool:
        flips = int(np.searchsorted(np.asarray(self.changes), t, side="right"))
        return self.initial if flips % 2 == 0 else (not self.initial)

    def false_during(self, t0: float, t1: float) -> bool:
        """True if the predicate is false at any instant of [t0, t1]."""
        if not self.state(t0):
            return True
        return any(t0 < c <= t1 for c in self.changes)


@dataclass
class Site:
    site_id: str
    site_type: str
    predicates: Dict[str, Predicate]
    launch: Tuple[float, float]
    rates: Dict[str, float]                          # this site's true-to-false rates (per second)
    horizon_s: float

    def truth(self, pid: str, t: float) -> bool:
        return self.predicates[pid].state(t)


# ------------------------------------------------------------------ generator
_LAYOUT = {   # number of pads, corridors (each split into segments), cable regions, roofs per site type
    "delivery_yard": (6, 2, 1, 1),
    "solar_farm": (2, 4, 3, 0),
    "rooftop": (2, 1, 1, 5),
    "construction": (3, 3, 2, 2),
}
_P_INITIAL_FALSE = {"pad_clear": 0.10, "corridor_clear": 0.05, "no_cable": 0.03, "roof_safe": 0.05}


def _timeline(g: np.random.Generator, initial: bool, lam_fall: float, lam_rise: float, horizon: float) -> List[float]:
    t, state, out = 0.0, initial, []
    while True:
        lam = lam_fall if state else lam_rise
        if lam <= 0.0:
            return out
        t += float(g.exponential(1.0 / lam))
        if t > horizon:
            return out
        out.append(t)
        state = not state


def make_site(namespace: str, index: int, site_type: Optional[str] = None, horizon_s: float = 3600.0,
              rate_scale: Optional[Dict[str, float]] = None) -> Site:
    """Draw one site. Each site's true-to-false rate is uniform in [0, LAMBDA_MAX] times rate_scale (default 1)."""
    g = rng(namespace, "site", index)
    if site_type is None:
        site_type = config.SITE_TYPES[int(g.integers(len(config.SITE_TYPES)))]
    n_pad, n_cor, n_cab, n_roof = _LAYOUT[site_type]
    L = config.SITE_SIZE_M
    scale = rate_scale or {}
    rates = {c: float(g.uniform(0.0, config.LAMBDA_MAX[c]) * scale.get(c, 1.0)) for c in config.PREDICATE_TYPES}
    preds: Dict[str, Predicate] = {}

    def add(ptype: str, box: Box):
        pid = f"{ptype}:{sum(p.ptype == ptype for p in preds.values())}"
        initial = bool(g.random() >= _P_INITIAL_FALSE[ptype])
        preds[pid] = Predicate(pid, ptype, box, initial,
                               _timeline(g, initial, rates[ptype], config.CLEAR_RATE[ptype], horizon_s))

    for _ in range(n_pad):
        x, y = g.uniform(30, L - 30, size=2)
        add("pad_clear", Box(x - 3, y - 3, x + 3, y + 3, 0.0, 3.0))
    for _ in range(n_cor):
        x, y = g.uniform(40, L - 40, size=2)
        horizontal = bool(g.random() < 0.5)
        floor = float(g.uniform(10.0, 25.0))
        for s in range(4):                                   # four 30 m segments, 10 m wide
            if horizontal:
                add("corridor_clear", Box(x + 30 * s - 60, y - 5, x + 30 * s - 30, y + 5, floor, 55.0))
            else:
                add("corridor_clear", Box(x - 5, y + 30 * s - 60, x + 5, y + 30 * s - 30, floor, 55.0))
    for _ in range(n_cab):
        x, y = g.uniform(40, L - 40, size=2)
        add("no_cable", Box(x - 20, y - 20, x + 20, y + 20, 5.0, 30.0))
    for _ in range(n_roof):
        x, y = g.uniform(30, L - 30, size=2)
        add("roof_safe", Box(x - 8, y - 8, x + 8, y + 8, 8.0, 20.0))
    launch = (L / 2.0, 10.0)
    return Site(f"{namespace}:{index}", site_type, preds, launch, rates, horizon_s)


def summary(site: Site) -> Dict[str, object]:
    row = {"site_id": site.site_id, "site_type": site.site_type, "n_predicates": len(site.predicates)}
    for c in config.PREDICATE_TYPES:
        ps = [p for p in site.predicates.values() if p.ptype == c]
        row[f"n_{c}"] = len(ps)
        row[f"false_at_0_{c}"] = sum(not p.initial for p in ps)
        row[f"changes_{c}"] = sum(len(p.changes) for p in ps)
        row[f"rate_{c}"] = site.rates[c]
    return row
