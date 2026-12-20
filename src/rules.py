"""Legs, the rule table and required predicates (plan v2, Eq. 1).

Every movement is a leg: transit, check approach, land, descend, low pass, substitute and return legs alike. A leg has a
swept volume V(a) (one axis-aligned box, or several for a path) and a use interval U(a) = [s_a, e_a]. Its required
predicates Q(a) are the site predicates whose boxes intersect the swept volume and whose type the rule table lists for
that leg kind. Q(a) is computed from geometry by the harness, never by the language model, and asks for positive
support: a predicate the model failed to mention is still required.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple

from sites import Box, Site

LEG_KINDS = ("transit", "approach", "land", "descend", "low_pass", "return")

# The rule table: which predicate types a leg kind relies on inside its swept volume.
FULL_RULES: Dict[str, FrozenSet[str]] = {
    "transit": frozenset({"corridor_clear", "no_cable", "roof_safe"}),
    "approach": frozenset({"corridor_clear", "no_cable", "roof_safe"}),
    "land": frozenset({"pad_clear", "corridor_clear", "no_cable"}),
    "descend": frozenset({"roof_safe", "corridor_clear", "no_cable"}),
    "low_pass": frozenset({"corridor_clear", "no_cable"}),
    "return": frozenset({"corridor_clear", "no_cable", "roof_safe"}),
}


@dataclass
class Leg:
    leg_id: str
    kind: str
    volumes: List[Box]
    s: float
    e: float
    task: Optional[str] = None                # task this leg serves (None for transit or return)
    checks: Optional[str] = None              # for an approach leg: the predicate the check at its end observes
    substitute_of: Optional[str] = None       # set when the leg replaces a refused leg
    meta: Dict[str, object] = field(default_factory=dict)

    def shifted(self, new_s: float) -> "Leg":
        d = new_s - self.s
        return Leg(self.leg_id, self.kind, self.volumes, self.s + d, self.e + d, self.task, self.checks,
                   self.substitute_of, dict(self.meta))


@dataclass(frozen=True)
class Requirement:
    pid: str
    footprint: Box          # the part of the predicate's box inside the swept volume; a record must cover it
    s: float
    e: float


def required(leg: Leg, site: Site, rules: Dict[str, FrozenSet[str]] = FULL_RULES) -> List[Requirement]:
    kinds = rules[leg.kind]
    out: Dict[str, Requirement] = {}
    for p in site.predicates.values():
        if p.ptype not in kinds:
            continue
        for v in leg.volumes:
            part = p.box.intersection(v)
            if part is None:
                continue
            # one requirement per predicate: the predicate box itself (checks always cover a whole predicate)
            out[p.pid] = Requirement(p.pid, p.box, leg.s, leg.e)
    return sorted(out.values(), key=lambda r: r.pid)


def column(box_xy: Tuple[float, float, float, float], z0: float, z1: float) -> Box:
    x0, y0, x1, y1 = box_xy
    return Box(x0, y0, x1, y1, z0, z1)


def land_leg(leg_id: str, site: Site, pad_pid: str, s: float, duration: float, task: Optional[str] = None,
             substitute_of: Optional[str] = None) -> Leg:
    b = site.predicates[pad_pid].box
    vol = Box(b.x0, b.y0, b.x1, b.y1, 0.0, 60.0)
    return Leg(leg_id, "land", [vol], s, s + duration, task=task, substitute_of=substitute_of,
               meta={"pad": pad_pid})


def approach_leg(leg_id: str, at_xy: Tuple[float, float], altitude: float, s: float, duration: float,
                 checks: str, half_width: float = 3.0) -> Leg:
    x, y = at_xy
    vol = Box(x - half_width, y - half_width, x + half_width, y + half_width, altitude, 60.0)
    return Leg(leg_id, "approach", [vol], s, s + duration, checks=checks, meta={"altitude": altitude})


def transit_leg(leg_id: str, a: Tuple[float, float], b: Tuple[float, float], s: float, duration: float,
                altitude: float = 65.0) -> Leg:
    vol = Box(min(a[0], b[0]) - 2, min(a[1], b[1]) - 2, max(a[0], b[0]) + 2, max(a[1], b[1]) + 2,
              altitude - 2, altitude + 2)
    return Leg(leg_id, "transit", [vol], s, s + duration)


def circular(leg: Leg, reqs: Sequence[Requirement]) -> bool:
    """An approach leg whose own requirements include the predicate it is going to check is circular."""
    return leg.kind == "approach" and leg.checks is not None and any(r.pid == leg.checks for r in reqs)
