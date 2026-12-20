"""Check procedures a planner can choose for one predicate (plan v2, Sections 5.3 and 5.4; amendment 1).

Three procedures per predicate, each a fixed geometry inside one locked class:

    pair   two hover looks 10 m above the predicate's top (class "<type>|pair"); confirms only if both confirm
    close  one hover look 10 m above the top, straight down (class "<type>|a0|d0|g0|hover")
    mid    one hover look 25 m above the top, straight down (class "<type>|a1|d0|g0|hover")

The drone leaves transit altitude above the predicate's centre, descends to the view height, looks, and climbs back.
That descent and climb is an approach leg: its column is checked against the rule table like any other leg, so a pad
under a cable span needs the cable span supported before the pad can be looked at, and a procedure whose column needs
the very predicate it is checking is dropped as circular. The observation time t_obs is the end of the last look.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import config
import sensing
from rules import FULL_RULES, Leg, required
from sites import Box, Site

PROCEDURES = ("pair", "close", "mid")
_VIEW_ABOVE_TOP = {"pair": 10.0, "close": 10.0, "mid": 25.0}


def _ceil(x: float) -> int:
    return int(math.ceil(x - 1e-9))


def class_id(ptype: str, proc: str) -> str:
    return {"pair": f"{ptype}|pair", "close": f"{ptype}|a0|d0|g0|hover", "mid": f"{ptype}|a1|d0|g0|hover"}[proc]


@dataclass(frozen=True)
class Procedure:
    pid: str
    ptype: str
    proc: str
    cls: str
    xy: Tuple[float, float]
    z_view: float
    dur: int                 # seconds from leaving transit altitude to regaining it
    obs_off: int             # seconds from leaving transit altitude to the end of the last look (t_obs)
    energy: int
    box: Box                 # approach column
    prereq: Tuple[str, ...]  # predicates the approach column needs (never the checked one)

    def miss(self, visibility: float) -> float:
        """True miss probability of this exact geometry (always at or below its class envelope)."""
        if self.proc == "pair":
            return sensing.pair_miss_prob(self.ptype, visibility)
        alt = _VIEW_ABOVE_TOP[self.proc]
        return sensing.miss_prob(self.ptype, alt, 0.0, 0.0, "hover", visibility)

    def approach_leg(self, s: float, leg_id: str) -> Leg:
        return Leg(leg_id, "approach", [self.box], s, s + self.dur, checks=self.pid,
                   meta={"altitude": self.z_view, "procedure": self.proc})


def procedure(site: Site, pid: str, proc: str) -> Optional[Procedure]:
    p = site.predicates[pid]
    b = p.box
    cx, cy = b.centre
    z = b.z1 + _VIEW_ABOVE_TOP[proc]
    drop = max(0.0, config.TRANSIT_ALT_M - z)
    rise = max(0.0, z - config.TRANSIT_ALT_M)            # a view above transit altitude climbs first
    looks = 2 if proc == "pair" else 1
    look_s = looks * config.VIEW_HOVER_S + (2 * config.PAIR_MOVE_S if proc == "pair" else 0.0)
    vert_s = (drop + rise) / config.VERT_SPEED_MS
    obs_off = _ceil(vert_s + look_s - (2 * config.PAIR_MOVE_S if proc == "pair" else 0.0) / 2)
    dur = _ceil(2 * vert_s + look_s)
    energy = _ceil(config.ENERGY_PER_S_HOVER * (vert_s + look_s) + config.ENERGY_PER_M_CLIMB * (drop + rise))
    x1 = cx + (10.0 if proc == "pair" else 0.0)
    box = Box(cx - 3.0, cy - 3.0, x1 + 3.0, cy + 3.0, min(z, config.TRANSIT_ALT_M), max(z, config.TRANSIT_ALT_M))
    leg = Leg("probe", "approach", [box], 0.0, float(dur), checks=pid)
    reqs = [r.pid for r in required(leg, site, FULL_RULES)]
    if pid in reqs:
        return None                                       # circular: the approach needs what it is going to check
    return Procedure(pid, p.ptype, proc, class_id(p.ptype, proc), (cx, cy), z, dur, obs_off, energy, box,
                     tuple(reqs))


def procedures(site: Site, pid: str) -> List[Procedure]:
    out = []
    for proc in PROCEDURES:
        pr = procedure(site, pid, proc)
        if pr is not None:
            out.append(pr)
    return out
