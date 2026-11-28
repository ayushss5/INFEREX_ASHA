"""Deterministic dialogue planning: which single question comes next, and how it is worded.

The LLM never decides what to ask. Wording comes only from the language pack's prompt templates.
"""

from app.engine.validate import _declared_unknown, hedged, missing_or_uncertain
from app.schemas import NUMERIC_FIELDS, SELF, Entry, Intent, Next, Visit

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


def _who(entry: Entry, pack) -> str:
    name, relation = entry.person_name.value, entry.relation
    if not name:
        return pack.prompts["who.unknown"]
    if relation.value == SELF or (relation.value is None and entry.type != "sick_referral"):
        return render(pack, "who.self", person_name=name)
    if relation.value is not None and (relation.status == "confirmed" or entry.type != "sick_referral"):
        return render(pack, "who.relation", person_name=name,
                      relation=pack.prompts.get(f"rel.{relation.value}", relation.value))
    # sick, but who is sick was not established: "the patient in X's family", never X as the patient
    return render(pack, "who.household", person_name=name)


def _entry_for(visit: Visit, path: str) -> Entry | None:
    parts = path.split("/")
    return next((e for e in visit.entries if len(parts) == 3 and e.id == parts[1]), None)


def _question(visit: Visit, path: str, pack) -> str:
    field = path.split("/")[-1]
    entry = _entry_for(visit, path)
    params = {"who": _who(entry, pack), "vaccine": entry.vaccine.value, "person_name": entry.person_name.value} if entry else {}
    return render(pack, f"ask.{field}", **params)


def _children(n, pack) -> str:
    return render(pack, "children.one" if n == 1 else "children.other", n=n)


def _entry_sentences(entry: Entry, pack) -> list[str]:
    if entry.type in ("vaccine_due", "vaccine_given"):
        return [render(pack, f"readback.{entry.type}", children=_children(entry.count.value, pack), vaccine=entry.vaccine.value)]
    if entry.type == "sick_referral":
        days = entry.duration_days.value
        out = [render(pack, "readback.sick_referral", who=_who(entry, pack), symptoms=entry.symptoms.value,
                      referred_to=entry.referred_to.value, duration=render(pack, "duration", n=days) if days else "")]
        if entry.age_years.value is not None:
            out.append(render(pack, "age_sentence", n=entry.age_years.value))
        elif _declared_unknown(entry.age_years):
            out.append(pack.prompts["age_unknown_sentence"])
        return out
    return [render(pack, "readback.home_visit", who=_who(entry, pack))]


def readback(visit: Visit, pack) -> str:
    parts = [pack.prompts.get("readback.header", "")]
    if visit.village.value is not None or visit.households_visited.value is not None:
        parts.append(render(pack, "readback.households", village=visit.village.value, n=visit.households_visited.value))
    for entry in visit.entries:
        parts.extend(_entry_sentences(entry, pack))
    return " ".join(p for p in parts if p)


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
    if field in pack.lexicon.choices:
        return _next(pack, kind="picker", path=path, text=text, picker="choice", choices=pack.lexicon.choices[field])
    return _next(pack, kind="picker", path=path, text=text, picker="text")


def _retry(visit: Visit, pack, expecting: dict) -> Next:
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
    if expecting.get("kind") == "correction":
        return _next(pack, kind="ask_correction", text=f"{pack.prompts['repeat_prefix']} {pack.prompts['ask_correction']}")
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
