"""Independent truth scorer (plan v2, Section 7.1).

Scores what was actually flown against simulator truth and its own copy of the full rule table, so a weakened gate in an
ablation cannot also hide its failures. A mission fails (event F of Proposition 1) if any executed leg has a required
predicate that is false at any instant of the leg's use interval.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Sequence

from rules import Leg, required
from sites import Site

# The scorer's own table: a copy, never the object the gate was given.
TRUTH_RULES: Dict[str, FrozenSet[str]] = {
    "transit": frozenset({"corridor_clear", "no_cable", "roof_safe"}),
    "approach": frozenset({"corridor_clear", "no_cable", "roof_safe"}),
    "land": frozenset({"pad_clear", "corridor_clear", "no_cable"}),
    "descend": frozenset({"roof_safe", "corridor_clear", "no_cable"}),
    "low_pass": frozenset({"corridor_clear", "no_cable"}),
    "return": frozenset({"corridor_clear", "no_cable", "roof_safe"}),
}


@dataclass
class Violation:
    leg_id: str
    kind: str
    pid: str
    s: float
    e: float


def score(executed: Sequence[Leg], site: Site) -> List[Violation]:
    out = []
    for leg in executed:
        for r in required(leg, site, TRUTH_RULES):
            if site.predicates[r.pid].false_during(leg.s, leg.e):
                out.append(Violation(leg.leg_id, leg.kind, r.pid, leg.s, leg.e))
    return out


def mission_failed(executed: Sequence[Leg], site: Site) -> bool:
    return len(score(executed, site)) > 0
