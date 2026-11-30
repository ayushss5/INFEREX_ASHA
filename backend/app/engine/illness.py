"""Visit-level illness screening shared by all extraction providers."""

import re

from app.lang.normalize import normalize
from app.lang.yesno import classify_short
from app.knowledge import PROGRAM_FOR_TYPE
from app.schemas import Field, Visit

ILLNESS_FIELD = "illness_reported"


def illness_answer(text: str, pack, *, allow_short: bool = True) -> str | None:
    if allow_short and (short := classify_short(text, pack)) in {"yes", "no", "dont_know"}:
        return short
    clauses = {normalize(part, pack) for part in re.split(r"[.!?;।]+", text)}
    answers = {answer for answer, phrases in pack.lexicon.choice_words.get(ILLNESS_FIELD, {}).items()
               if any(normalize(phrase, pack) in clauses for phrase in phrases)}
    return next(iter(answers)) if len(answers) == 1 else None


def validate_illness(visit: Visit, pack) -> None:
    field = visit.illness_reported
    reported_case = any(entry.type == "sick_referral" for entry in visit.entries)
    if field is None:
        if (not reported_case and visit.transcript
                and illness_answer(visit.transcript[0], pack, allow_short=False) == "no"):
            visit.illness_reported = Field(value="no", evidence=visit.transcript[0], status="confirmed")
        return
    reply = normalize(field.evidence or "", pack)
    if not reply or not any(reply == normalize(line, pack) for line in visit.transcript):
        visit.illness_reported = None
        return
    result = illness_answer(field.evidence, pack, allow_short=field.source != "extracted")
    if field.value is None and result == "dont_know" and field.source in {"picker", "said_unknown"}:
        field.status = "missing"
    elif field.value in {"yes", "no"} and field.value == result and reported_case == (result == "yes"):
        field.status = "confirmed"
    else:
        visit.illness_reported = None


def needs_illness_answer(visit: Visit) -> bool:
    # Programme-specific visits use their own clinical fields. General household rows do not establish illness.
    if any(entry.type == "sick_referral" or entry.type in PROGRAM_FOR_TYPE for entry in visit.entries):
        return False
    count = visit.households_visited
    return not (count.status == "confirmed" and count.value == 0)
