"""Server-side checks that decide every field's status. Model confidence is never the only gate.

A field is `confirmed` only when it has a value, its evidence is found in what the worker actually said,
it is in range and nothing contradicts it. Names that never appear in the transcript are removed.
"""

from app.engine.rules import apply_self_corrections
from app.lang.normalize import contains, normalize, occurrences, parse_int
from app.schemas import ENTRY_FIELDS, NUMERIC_FIELDS, RANGES, RELATIONS, REQUIRED, SELF, Entry, Field, Visit

HEDGE_WINDOW = 3  # in the visit report, words just before a value that can qualify it: "…में शायद बारह घर"


def _declared_unknown(field: Field) -> bool:
    """The worker said she does not know (in her description, or with the "don't know" choice). Kept as unknown."""
    return field.value is None and field.source in ("picker", "said_unknown")


def _unknown_is_said(field: Field, said: str, pack) -> bool:
    """A model may only mark a value as unknown if the quoted words are hers and contain a "don't know" phrase."""
    ev = field.evidence or ""
    return bool(ev) and contains(said, ev, pack) and any(contains(ev, p, pack) for p in pack.lexicon.dont_know)


def relation_codes(text: str, pack) -> set[str]:
    """The relations a text names, by the pack's words for them, also inflected ("उनकी बेटी", "মেয়ের" → daughter).
    A word inside a longer one counts once: "daughter in law" is daughter_in_law, not also daughter."""
    tokens = normalize(text, pack).split()
    spans = []
    for word, code in pack.lexicon.relations.items():
        phrase = normalize(word, pack).split()
        spans += [(i, i + len(phrase), code) for i in occurrences(tokens, phrase, pack)]
    return {c for s, e, c in spans if not any(s2 <= s and e <= e2 and (s2, e2) != (s, e) for s2, e2, _ in spans)}


def _relation_code(value, pack) -> str | None:
    """A relation code, or one of the pack's words for one. Anything else ("nephew") is not a relation the app
    records: None, so it stays unresolved and is asked about; it is never swapped for a different relation."""
    if value in RELATIONS or value == SELF:
        return value
    codes = relation_codes(str(value), pack)
    return codes.pop() if len(codes) == 1 else None


def _phrases(items: list[str], pack) -> list[list[str]]:
    return [p for p in (normalize(x, pack).split() for x in items) if p]


def _hedge_spans(tokens: list[str], pack) -> list[tuple[int, int]]:
    """Where in the words she sounds unsure: a hedge anywhere ("शायद", "i think"), or an approximating word right before
    a number ("about 7", "करीब 7"; "about her fever" and "PHC के करीब" are not unsure). Whole words only."""
    spans = [(i, i + len(p)) for p in _phrases(pack.lexicon.hedges, pack)
             for i in range(len(tokens) - len(p) + 1) if tokens[i : i + len(p)] == p]
    spans += [(i, i + len(p)) for p in _phrases(pack.lexicon.number_hedges, pack)
              for i in range(len(tokens) - len(p)) if tokens[i : i + len(p)] == p and tokens[i + len(p)].isdigit()]
    return spans


def hedged(field: Field, utterances: list[str], pack) -> bool:
    """She sounded unsure of this value ("शायद सात साल", "মনে হয় সাত বছর"), whatever confidence a model gave it.

    A reply to a question is unsure as a whole, wherever the hedge stands in it; in the visit report only the words
    just before the value count. "लगातार" is not "लगता है". A value picked on screen is explicit."""
    if field.source == "picker" or not field.evidence:
        return False
    ev = normalize(field.evidence, pack).split()
    if _hedge_spans(ev, pack):
        return True
    found = [(tokens, at) for tokens in (normalize(u, pack).split() for u in utterances) if (at := occurrences(tokens, ev, pack))]
    if not found:
        return False
    if field.source in ("clarified", "corrected"):
        return bool(_hedge_spans(found[-1][0], pack))   # the reply that gave this value
    return any(i - HEDGE_WINDOW <= s and e <= i for tokens, at in found for i in at for s, e in _hedge_spans(tokens, pack))


def _coerce_numeric(field: Field, pack) -> None:
    if isinstance(field.value, str):
        field.value = parse_int(field.value, pack)


def _value_supported(name: str, field: Field, pack) -> bool:
    """The value itself must be what the evidence says, not merely accompanied by some quote."""
    evidence = field.evidence or ""
    if name in NUMERIC_FIELDS:
        # after self-corrections, the quote must contain exactly this one number: "दस-बारह घर" (10-12) is ambiguous
        numbers = {t for t in apply_self_corrections(normalize(evidence, pack), pack).split() if t.isdigit()}
        return numbers == {str(field.value)}
    if name == "relation":
        forms = [k for k, v in pack.lexicon.relations.items() if v == field.value] + [str(field.value)]
        return any(contains(evidence, form, pack) for form in forms)
    return contains(evidence, str(field.value), pack)


def _status(name: str, field: Field, said: str, pack, utterances: list[str]) -> Field:
    field = field.model_copy()
    if name in NUMERIC_FIELDS:
        _coerce_numeric(field, pack)
    if name == "relation" and field.value is not None:
        code = _relation_code(field.value, pack)
        if code is None:
            return Field(evidence=field.evidence, source=field.source, status="missing")
        field.value = code
    if field.value is None:
        if field.source == "said_unknown" and not _unknown_is_said(field, said, pack):
            field.source = "extracted"   # unsupported "unknown" claim: ask her instead
        field.status = "missing"
        return field
    if name == "person_name" and field.source != "picker" and not contains(said, str(field.value), pack):
        return Field(source=field.source, status="missing")
    status = "confirmed"
    if field.source != "picker" and (
        not field.evidence or not contains(said, field.evidence, pack) or not _value_supported(name, field, pack)
    ):
        status = "needs_check"
    if field.source == "extracted" and field.confidence is not None and field.confidence < 0.7:
        status = "needs_check"
    if hedged(field, utterances, pack):
        status = "needs_check"
    low, high = RANGES.get(name, (None, None))
    if low is not None and isinstance(field.value, int) and not low <= field.value <= high:
        status = "needs_check"
    field.status = status
    return field


def _entry_key(entry: Entry) -> tuple:
    return (entry.type, entry.vaccine.value, entry.person_name.value, entry.relation.value)


def validate_visit(visit: Visit, pack) -> Visit:
    v = visit.model_copy(deep=True)
    said = " ".join(v.transcript)
    v.village = _status("village", v.village, said, pack, v.transcript)
    v.households_visited = _status("households_visited", v.households_visited, said, pack, v.transcript)
    seen: set[tuple] = set()
    for entry in v.entries:
        for name in ENTRY_FIELDS:
            setattr(entry, name, _status(name, getattr(entry, name), said, pack, v.transcript))
        key = _entry_key(entry)
        if key in seen:
            for name in ENTRY_FIELDS:
                fld = getattr(entry, name)
                if fld.value is not None:
                    fld.status = "needs_check"
        seen.add(key)
    if v.households_visited.value == 0 and v.entries:
        v.households_visited.status = "needs_check"
    return v


def _required(visit: Visit):
    for name in REQUIRED["visit"]:
        yield name, getattr(visit, name)
    for entry in visit.entries:
        for name in REQUIRED[entry.type]:
            yield f"entries/{entry.id}/{name}", getattr(entry, name)


# Questions about these fields name the patient ("{who} की उम्र कितनी है?"). When she has said she does not know who
# is sick, none of them is asked: the record stays incomplete and flagged for the supervisor instead.
IDENTITY_DEPENDENT = ("symptoms", "referred_to", "age_years", "duration_days")


def missing_or_uncertain(visit: Visit) -> list[str]:
    """Paths still to ask about, in asking order. Fields the worker declared unknown are not re-asked; who the patient
    is to someone cannot be asked when she does not know that person's name; and when she does not know who is sick,
    nothing that names the patient is asked."""
    skip = {f"entries/{e.id}/relation" for e in visit.entries if _declared_unknown(e.person_name)}
    skip |= {f"entries/{e.id}/{f}" for e in visit.entries if e.type == "sick_referral" and _declared_unknown(e.relation)
             for f in IDENTITY_DEPENDENT}
    return [path for path, fld in _required(visit)
            if fld.status != "confirmed" and not _declared_unknown(fld) and path not in skip]


def is_complete(visit: Visit) -> bool:
    return all(fld.status == "confirmed" for _, fld in _required(visit))
