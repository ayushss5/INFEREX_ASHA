"""Wire and domain types. Keys are snake_case end to end (frontend mirrors them in src/lib/types.ts)."""

from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field as PField

from app.knowledge import CHOICE_FIELDS, PROGRAM_RANGES, PROGRAMS

FieldStatus = Literal["confirmed", "needs_check", "missing"]
FieldSource = Literal["extracted", "clarified", "corrected", "picker", "seed", "said_unknown"]
# pregnancy / newborn / child are programme visits (ANC, HBNC/SSBSK, HBYC/SSBSK): see app/knowledge/programs.json
EntryType = Literal["vaccine_due", "vaccine_given", "sick_referral", "home_visit", "pregnancy", "newborn", "child"]
Intent = Literal["confirm", "deny", "correct", "answer", "unclear", "dont_know"]
# how an utterance reached the app, as the client declared it: spoken into the mic, typed, a demo clip, a tap on screen
UtteranceSource = Literal["live", "typed", "scripted", "picker"]

PROGRAM_FIELDS = ["pregnancy_month", "anc_checkups", "baby_age_days", "delivery_place", "breastfeeding", "child_age_months",
                  "immunization_up_to_date"]
ENTRY_FIELDS = ["person_name", "relation", "age_years", "vaccine", "count", "symptoms", "duration_days", "referred_to",
                *PROGRAM_FIELDS]
NUMERIC_FIELDS = {"households_visited", "age_years", "count", "duration_days",
                  "pregnancy_month", "anc_checkups", "baby_age_days", "child_age_months"}
RANGES = {"age_years": (0, 120), "duration_days": (0, 365), "households_visited": (0, 200), "count": (1, 50),
          **PROGRAM_RANGES}
# Who the sick person is to the named person. No other relation is recorded: anything else stays unresolved.
RELATIONS = ("son", "daughter", "wife", "husband", "mother", "father", "grandson", "granddaughter", "daughter_in_law")
SELF = "self"  # the named person is the patient, recorded only when she says so
NO_REFERRAL = "No referral"  # explicit absence, distinct from a missing or unknown destination
REQUIRED: dict[str, list[str]] = {
    "visit": ["village", "households_visited"],
    "vaccine_due": ["vaccine", "count"],
    "vaccine_given": ["vaccine", "count"],
    # relation right after the name: every later question and the read-back say who the patient is
    "sick_referral": ["person_name", "relation", "symptoms", "referred_to", "age_years"],
    "home_visit": [],
    # programme visits: required fields come only from the verified knowledge file
    **{p["entry_type"]: list(p["required_fields"]) for p in PROGRAMS},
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
    pregnancy_month: Field = PField(default_factory=Field)
    anc_checkups: Field = PField(default_factory=Field)
    baby_age_days: Field = PField(default_factory=Field)
    delivery_place: Field = PField(default_factory=Field)
    breastfeeding: Field = PField(default_factory=Field)
    child_age_months: Field = PField(default_factory=Field)
    immunization_up_to_date: Field = PField(default_factory=Field)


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
    transcript_sources: list[UtteranceSource | None] = []  # one per transcript line; None for lines from older clients
    history: list[HistoryItem] = []
    is_synthetic: bool = True
    confirmed_at: datetime | None = None
    confirmation_token: str | None = None  # issued by the server with ready_to_save; a save needs it (engine/confirmation)


class PatchOp(BaseModel):
    op: Literal["set", "add_entry", "remove_entry"]
    path: str
    value: str | int | dict | None = None
    evidence: str | None = None


class TurnResult(BaseModel):
    intent: Intent
    ops: list[PatchOp] = []


class Next(BaseModel):
    kind: Literal["ask", "readback", "repeat", "picker", "ask_correction", "identity_check", "ready_to_save"]
    path: str | None = None
    text: str = ""
    audio_url: str | None = None
    picker: Literal["number", "choice", "text"] | None = None
    choices: list[str] | None = None
    candidate: str | None = None  # a nearby spelling to verify before changing the patient record
    readback_token: str | None = None  # with a read-back: the client sends it back with the yes
