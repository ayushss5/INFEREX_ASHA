"""Estimated incentives from confirmed visits using ILLUSTRATIVE sample rates (not official NHM rates)."""

import json
from pathlib import Path

from pydantic import BaseModel

from app.engine.validate import required_fields
from app.schemas import NO_REFERRAL, Visit

RATES = json.loads((Path(__file__).parent / "incentive_rates.json").read_text(encoding="utf-8"))
LABEL: str = RATES["label"]


class Line(BaseModel):
    visit_id: str
    entry_id: str
    type: str
    amount_inr: int


class Incomplete(BaseModel):
    visit_id: str
    entry_id: str
    reason: str


class IncentiveSummary(BaseModel):
    earned_inr: int = 0
    pending_inr: int = 0
    completed: list[Line] = []
    pending: list[Line] = []
    incomplete: list[Incomplete] = []
    label: str = LABEL
    currency: str = "INR"


def _amount(entry, rate: int) -> int:
    count = entry.count.value if entry.type in RATES["multiply_by_count"] else 1
    return rate * (count if isinstance(count, int) else 1)


def compute_incentives(visits: list[Visit]) -> IncentiveSummary:
    s = IncentiveSummary()
    for visit in visits:
        if visit.confirmed_at is None:
            continue
        for entry in visit.entries:
            missing = [f for f in required_fields(entry) if getattr(entry, f).status != "confirmed"]
            if missing:
                s.incomplete.append(Incomplete(visit_id=visit.id, entry_id=entry.id, reason=f"{missing[0]} missing"))
                continue
            if entry.type == "sick_referral" and entry.referred_to.value == NO_REFERRAL:
                continue
            if entry.type in RATES["per_entry"]:
                line = Line(visit_id=visit.id, entry_id=entry.id, type=entry.type, amount_inr=_amount(entry, RATES["per_entry"][entry.type]))
                s.completed.append(line)
                s.earned_inr += line.amount_inr
            elif entry.type in RATES["pending_per_entry"]:
                line = Line(visit_id=visit.id, entry_id=entry.id, type=entry.type, amount_inr=_amount(entry, RATES["pending_per_entry"][entry.type]))
                s.pending.append(line)
                s.pending_inr += line.amount_inr
    return s
