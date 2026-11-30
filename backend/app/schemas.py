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
# patient_name and referred are appended so the existing field order (and the CSV columns built from it) is unchanged
ENTRY_FIELDS = ["person_name", "relation", "age_years", "vaccine", "count", "symptoms", "duration_days", "referred_to",
                *PROGRAM_FIELDS, "patient_name", "referred"]
NUMERIC_FIELDS = {"households_visited", "age_years", "count", "duration_days",
                  "pregnancy_month", "anc_checkups", "baby_age_days", "child_age_months"}
RANGES = {"age_years": (0, 120), "duration_days": (0, 365), "households_visited": (0, 200), "count": (1, 50),
          **PROGRAM_RANGES}
# relation: who the sick person is to the named person (person_name). When no one else is named and she gives the
# patient as her own relative ("my mother Sita"), it is the relation to the person speaking, and patient_name holds the
# patient's own name. No other relation is recorded: anything else stays unresolved.
RELATIONS = ("son", "daughter", "wife", "husband", "mother", "father", "grandson", "granddaughter", "daughter_in_law",
             "brother", "sister")
SELF = "self"  # the named person is the patient: she said so, named the patient in reply to "what is the name?", or
               # made the name the subject of the illness ("Rahul is unwell", "राहुल को बुखार है")
NO_REFERRAL = "No referral"  # explicit absence, distinct from a missing or unknown destination
REQUIRED: dict[str, list[str]] = {
    "visit": ["village", "households_visited"],
    "vaccine_due": ["vaccine", "count"],
    "vaccine_given": ["vaccine", "count"],
    # relation right after the name: every later question and the read-back say who the patient is. Then how long they
    # have been unwell, whether she referred them, and only then where (validate.required_fields adjusts this list)
    "sick_referral": ["person_name", "relation", "symptoms", "duration_days", "referred", "referred_to", "age_years"],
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
    patient_name: Field = PField(default_factory=Field)   # the patient's own name when the patient is someone's relative
    referred: Field = PField(default_factory=Field)       # "yes" / "no": did she refer the patient (referred_to says where)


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
    illness_reported: Field | None = None
    entries: list[Entry] = []
    transcript: list[str] = []
    transcript_sources: list[UtteranceSource | None] = []  # one per transcript line; None for lines from older clients
    history: list[HistoryItem] = []
    is_synthetic: bool = True
    confirmed_at: datetime | None = None
    confirmation_token: str | None = None  # issued by the server with ready_to_save; a save needs it (engine/confirmation)

    def record_data(self) -> dict:
        data = self.model_dump(mode="json")
        if self.illness_reported is None:
            # Preserve the signed payload and idempotency digest of records written before illness screening.
            data.pop("illness_reported")
        return data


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
