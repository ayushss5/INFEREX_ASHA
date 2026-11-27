"""Wire and domain types. Keys are snake_case end to end (frontend mirrors them in src/lib/types.ts)."""

from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field as PField

FieldStatus = Literal["confirmed", "needs_check", "missing"]
FieldSource = Literal["extracted", "clarified", "corrected", "picker", "seed", "said_unknown"]
EntryType = Literal["vaccine_due", "vaccine_given", "sick_referral", "home_visit"]
Intent = Literal["confirm", "deny", "correct", "answer", "unclear", "dont_know"]

ENTRY_FIELDS = ["person_name", "relation", "age_years", "vaccine", "count", "symptoms", "duration_days", "referred_to"]
NUMERIC_FIELDS = {"households_visited", "age_years", "count", "duration_days"}
RANGES = {"age_years": (0, 120), "duration_days": (0, 365), "households_visited": (0, 200), "count": (1, 50)}
REQUIRED: dict[str, list[str]] = {
    "visit": ["village", "households_visited"],
    "vaccine_due": ["vaccine", "count"],
    "vaccine_given": ["vaccine", "count"],
    "sick_referral": ["person_name", "symptoms", "referred_to", "age_years"],
    "home_visit": [],
}


def _id() -> str:
    return uuid4().hex


class Field(BaseModel):
    value: str | int | None = None
    evidence: str | None = None
    confidence: float | None = None
    status: FieldStatus = "missing"
    source: FieldSource = "extracted"


class Entry(BaseModel):
    id: str = PField(default_factory=_id)
    type: EntryType
    person_name: Field = PField(default_factory=Field)
    relation: Field = PField(default_factory=Field)
    age_years: Field = PField(default_factory=Field)
    vaccine: Field = PField(default_factory=Field)
    count: Field = PField(default_factory=Field)
    symptoms: Field = PField(default_factory=Field)
    duration_days: Field = PField(default_factory=Field)
    referred_to: Field = PField(default_factory=Field)


class HistoryItem(BaseModel):
    at: datetime
    path: str
    old: str | int | None = None
    new: str | int | None = None
    source: FieldSource


class Visit(BaseModel):
    id: str = PField(default_factory=_id)
    worker_id: str
    language: str
    village: Field = PField(default_factory=Field)
    households_visited: Field = PField(default_factory=Field)
    entries: list[Entry] = []
    transcript: list[str] = []
    history: list[HistoryItem] = []
    is_synthetic: bool = True
    confirmed_at: datetime | None = None


class PatchOp(BaseModel):
    op: Literal["set", "add_entry", "remove_entry"]
    path: str
    value: str | int | dict | None = None
    evidence: str | None = None


class TurnResult(BaseModel):
    intent: Intent
    ops: list[PatchOp] = []


class Next(BaseModel):
    kind: Literal["ask", "readback", "repeat", "picker", "ask_correction", "ready_to_save"]
    path: str | None = None
    text: str = ""
    audio_url: str | None = None
    picker: Literal["number", "choice", "text"] | None = None
    choices: list[str] | None = None
