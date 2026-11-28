"""Deterministic dialogue planning: which single question comes next, and how it is worded.

The LLM never decides what to ask. Wording comes only from the language pack's prompt templates.
"""

from app.engine.validate import _declared_unknown, hedged, missing_or_uncertain
from app.schemas import ENTRY_FIELDS, NO_REFERRAL, NUMERIC_FIELDS, SELF, Entry, Field, Intent, Next, Visit

MAX_ATTEMPTS = 2


class _Unknown(dict):
    def __init__(self, unknown: str, **kw):
        super().__init__(**kw)
        self.unknown = unknown

    def __missing__(self, key):
        return self.unknown


def render(pack, key: str, **params) -> str:
    unknown = pack.prompts.get("unknown", "?")
    clean = {k: unknown if v is None else v for k, v in params.items()}
    return pack.prompts[key].format_map(_Unknown(unknown, **clean))


def _confirmed(field: Field):
    return field.value if field.status == "confirmed" else None


def _who(entry: Entry, pack, *, confirmed_only: bool = False) -> str:
    name = _confirmed(entry.person_name) if confirmed_only else entry.person_name.value
    relation = entry.relation
    value = _confirmed(relation) if confirmed_only else relation.value
    if not name:
        return pack.prompts["who.unknown"]
    if value == SELF or (value is None and entry.type != "sick_referral"):
        return render(pack, "who.self", person_name=name)
    if value is not None and (relation.status == "confirmed" or entry.type != "sick_referral"):
        return render(pack, "who.relation", person_name=name,
                      relation=pack.prompts.get(f"rel.{value}", value))
    # sick, but who is sick was not established: "the patient in X's family", never X as the patient
    return render(pack, "who.household", person_name=name)


def _entry_for(visit: Visit, path: str) -> Entry | None:
    parts = path.split("/")
    return next((e for e in visit.entries if len(parts) == 3 and e.id == parts[1]), None)


def _question(visit: Visit, path: str, pack) -> str:
    field = path.split("/")[-1]
    entry = _entry_for(visit, path)
    params = {"who": _who(entry, pack), "vaccine": entry.vaccine.value, "person_name": entry.person_name.value} if entry else {}
    by_role = f"ask.{field}.{entry.type}" if entry else None   # "the mother's name", not "the sick person's name"
    return render(pack, by_role if by_role in pack.prompts else f"ask.{field}", **params)


def _children(n, pack) -> str:
    return render(pack, "children.one" if n == 1 else "children.other", n=n)


PROGRAM_SENTENCES = {   # entry type -> its facts, in read-back order
    "pregnancy": ("pregnancy_month", "anc_checkups"),
    "newborn": ("baby_age_days", "delivery_place", "breastfeeding"),
    "child": ("child_age_months", "immunization_up_to_date"),
}


def _program_sentences(entry: Entry, pack) -> list[str]:
    """Only confirmed facts are read back as facts; anything else is left out and flagged below the read-back."""
    who = _who(entry, pack, confirmed_only=True)
    out = []
    for name in PROGRAM_SENTENCES[entry.type]:
        value = _confirmed(getattr(entry, name))
        if value is None:
            continue
        key = f"readback.{name}.{value}" if f"readback.{name}.{value}" in pack.prompts else f"readback.{name}"
        out.append(render(pack, key, who=who, n=value))
    return out


def _entry_sentences(entry: Entry, pack) -> list[str]:
    if entry.type in ("vaccine_due", "vaccine_given"):
        count, vaccine = _confirmed(entry.count), _confirmed(entry.vaccine)
        if count is not None and vaccine is not None:
            return [render(pack, f"readback.{entry.type}", children=_children(count, pack), vaccine=vaccine)]
        details = ", ".join(f"{pack.ui[f'field.{key}']} {value}"
                            for key, value in (("vaccine", vaccine), ("count", count)) if value is not None)
        return [render(pack, "readback.partial_entry", event=pack.ui[f"entry.{entry.type}"], details=details)] if details else []

    who = _who(entry, pack, confirmed_only=True)
    program = _program_sentences(entry, pack) if entry.type in PROGRAM_SENTENCES else []
    symptoms, facility, days = map(_confirmed, (entry.symptoms, entry.referred_to, entry.duration_days))
    no_referral = facility == NO_REFERRAL
    if no_referral:
        facility = None
    duration = render(pack, "duration", n=days) if days else ""
    if symptoms is not None and facility is not None:
        out = [render(pack, "readback.sick_referral", who=who, symptoms=symptoms, referred_to=facility, duration=duration)]
    elif symptoms is not None:
        out = [render(pack, "readback.sick_symptoms", who=who, symptoms=symptoms, duration=duration)]
    elif facility is not None:
        out = [render(pack, "readback.sick_referred", who=who, referred_to=facility)]
    elif entry.type == "home_visit" and _confirmed(entry.person_name) is not None:
        out = [render(pack, "readback.home_visit", who=who)]
    else:
        out = []
    out = program + out
    if no_referral:
        out.append(pack.prompts["readback.no_referral"])
    if (age := _confirmed(entry.age_years)) is not None:
        out.append(render(pack, "age_sentence", n=age))
    elif entry.type == "sick_referral" and _declared_unknown(entry.age_years):
        out.append(pack.prompts["age_unknown_sentence"])
    return out


def readback(visit: Visit, pack) -> str:
    parts = [pack.prompts.get("readback.header", "")]
    village, count = _confirmed(visit.village), _confirmed(visit.households_visited)
    if village is not None and count is not None:
        key = "readback.households.one" if count == 1 and "readback.households.one" in pack.prompts else "readback.households"
        parts.append(render(pack, key, village=village, n=count))
    elif count is not None:
        key = ("readback.households_only.one" if count == 1 and "readback.households_only.one" in pack.prompts
               else "readback.households_only")
        parts.append(render(pack, key, n=count))
    elif village is not None:
        parts.append(render(pack, "readback.village_only", village=village))
    for entry in visit.entries:
        parts.extend(_entry_sentences(entry, pack))
    if any(getattr(entry, field).status == "needs_check" for entry in visit.entries for field in ENTRY_FIELDS):
        parts.append(pack.prompts["readback.unconfirmed"])
    return " ".join(p for p in parts if p) or pack.prompts["readback.no_details"]


def _next(pack, **kw) -> Next:
    return Next(**kw)  # audio_url is attached by the API layer (hash key, never text in URLs)


def _picker(visit: Visit, pack, expecting: dict) -> Next:
    if expecting.get("kind") == "confirm":
        return _next(pack, kind="picker", text=pack.prompts["picker_hint"], picker="choice",
                     choices=pack.lexicon.choices.get("yes_no", []))
    path = expecting["path"]
    field = path.split("/")[-1]
    text = f"{_question(visit, path, pack)} {pack.prompts['picker_hint']}"
    if field in NUMERIC_FIELDS:
        return _next(pack, kind="picker", path=path, text=text, picker="number")
    if field == "relation":
        entry = _entry_for(visit, path)
        text = render(pack, "identity.recovery", person_name=entry.person_name.value if entry else None)
    if field in pack.lexicon.choices:
        return _next(pack, kind="picker", path=path, text=text, picker="choice", choices=pack.lexicon.choices[field])
    return _next(pack, kind="picker", path=path, text=text, picker="text")


def spelling_check(visit: Visit, pack, path: str, candidate: str) -> Next:
    entry = _entry_for(visit, path)
    return _next(pack, kind="identity_check", path=path, candidate=candidate,
                 text=render(pack, "identity.spelling", person_name=entry.person_name.value, candidate=candidate))


def identity_recovery(visit: Visit, pack, path: str) -> Next:
    return _picker(visit, pack, {"kind": "answer", "path": path})


def _retry(visit: Visit, pack, expecting: dict) -> Next:
    if expecting.get("kind") == "correction":
        return _next(pack, kind="ask_correction", text=f"{pack.prompts['repeat_prefix']} {pack.prompts['ask_correction']}")
    if expecting.get("attempt", 0) + 1 >= MAX_ATTEMPTS:
        return _picker(visit, pack, expecting)
    if expecting.get("kind") == "answer":
        path = expecting["path"]
        question = _question(visit, path, pack)
        entry = _entry_for(visit, path)
        field = getattr(entry, path.split("/")[-1]) if entry else getattr(visit, path, None)
        if field is not None and hedged(field, visit.transcript, pack):   # she answered, but sounded unsure
            return _next(pack, kind="repeat", path=path, text=render(pack, "repeat_unsure", question=question))
        return _next(pack, kind="repeat", path=path, text=f"{pack.prompts['repeat_prefix']} {question}")
    return _next(pack, kind="repeat", text=pack.prompts["repeat_yes_no"])


def plan_next(visit: Visit, pack, expecting: dict | None, last_intent: Intent | None) -> Next:
    expecting = expecting or {}
    if last_intent == "unclear":
        return _retry(visit, pack, expecting)
    if last_intent == "deny":
        return _next(pack, kind="ask_correction", text=pack.prompts["ask_correction"])
    pending = missing_or_uncertain(visit)
    if pending:
        path = pending[0]
        if last_intent == "answer" and expecting.get("kind") == "answer" and expecting.get("path") == path:
            return _retry(visit, pack, expecting)
        return _next(pack, kind="ask", path=path, text=_question(visit, path, pack))
    if last_intent == "confirm":
        return _next(pack, kind="ready_to_save", text="")
    return _next(pack, kind="readback", text=f"{readback(visit, pack)} {pack.prompts['readback.question']}")
