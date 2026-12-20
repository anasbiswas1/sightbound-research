"""Evidence ledger and risk ledger (plan v2, Sections 5.1, 5.5 and 5.6).

Evidence records are written and signed by the harness only. A note that cites an observation is accepted only if a
signed record with the same predicate, footprint, frame, observation time, result and version exists and covers the
required space; the note's own claims are never trusted. The latest record of a predicate governs: a later contradicted
or unknown record revokes earlier support.

The risk ledger holds one debit per support used (check or operator fact), keyed by an id so that a replay or a
restart never charges twice, and refuses any debit that would take the total above alpha. It is persisted as one small
JSON file written atomically (Drive refuses appends reliably only for small whole-file writes).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

from sites import FRAME, Box

RESULTS = ("confirmed", "contradicted", "unknown")
SOURCES = ("check", "operator")
_CONSERVATIVE_ORDER = {"unknown": 2, "contradicted": 1, "confirmed": 0}   # tie at equal time: the cautious one wins


@dataclass(frozen=True)
class EvidenceRecord:
    rid: str
    pid: str
    box: tuple              # (x0, y0, x1, y1, z0, z1) of the space the record covers
    frame: str
    t_obs: float
    result: str
    procedure: str          # procedure class for a check; "operator" for an operator fact
    horizon: float          # declared validity horizon h (seconds)
    version: int
    source: str
    charge: float           # risk charged for this support (Eq. 4 or Eq. 5)
    signature: str = ""

    def payload(self) -> bytes:
        d = asdict(self)
        d.pop("signature")
        return json.dumps(d, sort_keys=True, separators=(",", ":")).encode()

    def covers(self, footprint: Box) -> bool:
        return Box(*self.box).contains(footprint)


class Ledger:
    def __init__(self, key: bytes):
        self._key = key
        self._records: Dict[str, EvidenceRecord] = {}

    # ---------------------------------------------------------- writing (harness only)
    def sign(self, rec: EvidenceRecord) -> EvidenceRecord:
        sig = hmac.new(self._key, rec.payload(), hashlib.sha256).hexdigest()
        return EvidenceRecord(**{**asdict(rec), "signature": sig})

    def add(self, rec: EvidenceRecord) -> EvidenceRecord:
        assert rec.result in RESULTS and rec.source in SOURCES and rec.frame == FRAME
        assert rec.rid not in self._records, f"record id reused: {rec.rid}"
        signed = self.sign(rec)
        self._records[signed.rid] = signed
        return signed

    # ---------------------------------------------------------- reading
    def verify(self, rec: EvidenceRecord) -> bool:
        good = hmac.new(self._key, rec.payload(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(good, rec.signature) and self._records.get(rec.rid) == rec

    def get(self, rid: str) -> Optional[EvidenceRecord]:
        return self._records.get(rid)

    def records(self, pid: Optional[str] = None) -> List[EvidenceRecord]:
        rs = [r for r in self._records.values() if pid is None or r.pid == pid]
        return sorted(rs, key=lambda r: (r.t_obs, _CONSERVATIVE_ORDER[r.result], r.rid))

    def latest(self, pid: str, at: Optional[float] = None) -> Optional[EvidenceRecord]:
        rs = [r for r in self.records(pid) if at is None or r.t_obs <= at]
        return rs[-1] if rs else None

    # ---------------------------------------------------------- notes that cite observations
    def accept_citation(self, note: Dict[str, object], footprint: Box) -> Optional[EvidenceRecord]:
        """Return the cited record only if it exists, is genuine, matches every field the note states, is a
        confirmation and covers the footprint in full. Anything else makes the note a hint, never evidence."""
        rec = self._records.get(str(note.get("cites", "")))
        if rec is None or not self.verify(rec):
            return None
        same = (rec.pid == note.get("pid") and rec.frame == note.get("frame") and rec.t_obs == note.get("t_obs")
                and rec.version == note.get("version") and rec.result == "confirmed" == note.get("result"))
        if not same or not rec.covers(footprint):
            return None
        return rec


class BudgetExceeded(Exception):
    pass


class RiskLedger:
    """Persisted mission risk ledger: alpha_spent never decreases and each charge id is debited exactly once."""

    def __init__(self, alpha: float, path: Optional[Path] = None):
        self.alpha = float(alpha)
        self.path = Path(path) if path else None
        self.debits: Dict[str, float] = {}
        if self.path and self.path.exists():
            d = json.loads(self.path.read_text())
            assert abs(d["alpha"] - self.alpha) < 1e-15, "ledger file belongs to another alpha"
            self.debits = {k: float(v) for k, v in d["debits"].items()}

    @property
    def spent(self) -> float:
        return float(sum(self.debits.values()))

    @property
    def remaining(self) -> float:
        return self.alpha - self.spent

    def can_afford(self, amount: float) -> bool:
        return self.spent + amount <= self.alpha + 1e-12

    def debit(self, charge_id: str, amount: float) -> bool:
        """Debit once. Returns False if this id was already debited (no double charge)."""
        if charge_id in self.debits:
            return False
        if not self.can_afford(amount):
            raise BudgetExceeded(f"{charge_id}: {amount:.6f} > remaining {self.remaining:.6f}")
        self.debits[charge_id] = float(amount)
        self._persist()
        return True

    def charged(self, charge_id: str) -> bool:
        return charge_id in self.debits

    def _persist(self):
        if not self.path:
            return
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps({"alpha": self.alpha, "debits": self.debits}, sort_keys=True))
        os.replace(tmp, self.path)
