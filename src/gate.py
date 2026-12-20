"""The gate: the only path from the harness to the flight controller (plan v2, Eq. 2 and Algorithm 1).

A leg runs only if, for every required predicate, the latest signed record of that predicate is a confirmation that
covers the predicate's footprint, was taken no later than the start of use, stays valid past the end of use, and has its
risk charge already debited in the mission risk ledger. Contradicted and unknown records block. An approach leg that
needs the very predicate it is flying to check is refused as circular. The gate is called at dispatch time with the
actual start time, so a delay or a restart that pushes the use past a record's horizon is refused.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional

from ledger import Ledger, RiskLedger
from rules import FULL_RULES, Leg, Requirement, circular, required
from sites import Site


@dataclass
class Decision:
    allowed: bool
    leg_id: str
    reason: str
    missing: Optional[str] = None
    support: Dict[str, str] = field(default_factory=dict)       # pid -> record id used
    requirements: List[str] = field(default_factory=list)


def gate(leg: Leg, site: Site, ledger: Ledger, risk: RiskLedger, now: Optional[float] = None,
         rules: Dict[str, FrozenSet[str]] = FULL_RULES) -> Decision:
    if now is not None and now > leg.s:                 # delayed or restarted: re-time the leg before judging it
        leg = leg.shifted(now)
    reqs: List[Requirement] = required(leg, site, rules)
    names = [r.pid for r in reqs]
    if circular(leg, reqs):
        return Decision(False, leg.leg_id, "circular: the approach needs the predicate it is going to check",
                        leg.checks, requirements=names)
    support = {}
    for r in reqs:
        rec = ledger.latest(r.pid, at=leg.s)
        if rec is None:
            return Decision(False, leg.leg_id, "no evidence", r.pid, support, names)
        if not ledger.verify(rec):
            return Decision(False, leg.leg_id, "record signature invalid", r.pid, support, names)
        if rec.result != "confirmed":
            return Decision(False, leg.leg_id, f"latest record is {rec.result}", r.pid, support, names)
        if not rec.covers(r.footprint):
            return Decision(False, leg.leg_id, "record does not cover the footprint", r.pid, support, names)
        if rec.t_obs > leg.s:
            return Decision(False, leg.leg_id, "evidence taken after use starts", r.pid, support, names)
        if rec.t_obs + rec.horizon < leg.e:
            return Decision(False, leg.leg_id, "evidence expires before use ends", r.pid, support, names)
        if not risk.charged(rec.rid):
            return Decision(False, leg.leg_id, "support not charged to the risk ledger", r.pid, support, names)
        support[r.pid] = rec.rid
    return Decision(True, leg.leg_id, "ok", None, support, names)


def dispatch_task(candidates: List[Leg], site: Site, ledger: Ledger, risk: RiskLedger, now: Optional[float] = None,
                  max_retries: int = None, rules: Dict[str, FrozenSet[str]] = FULL_RULES) -> List[Decision]:
    """Try the original leg, then its substitutes in order, each through the same gate with its own full
    requirements; stop at the first allowed leg or after max_retries substitutes (the task is then refused)."""
    import config
    max_retries = config.MAX_RETRIES if max_retries is None else max_retries
    out = []
    for i, leg in enumerate(candidates[: 1 + max_retries]):
        d = gate(leg, site, ledger, risk, now=now, rules=rules)
        out.append(d)
        if d.allowed:
            break
    return out
