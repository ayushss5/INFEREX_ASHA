"""Server-side checks that decide every field's status. Model confidence is never the only gate.

A field is `confirmed` only when it has a value, its evidence is found in what the worker actually said,
it is in range and nothing contradicts it. Names that never appear in the transcript are removed.
"""

from app.engine.rules import apply_self_corrections
from app.lang.normalize import contains, normalize, parse_int
from app.schemas import ENTRY_FIELDS, NUMERIC_FIELDS, RANGES, REQUIRED, Entry, Field, Visit


def _declared_unknown(field: Field) -> bool:
    """The worker said she does not know (in her description, or with the "don't know" choice). Kept as unknown."""
    return field.value is None and field.source in ("picker", "said_unknown")


def _unknown_is_said(field: Field, said: str, pack) -> bool:
    """A model may only mark a value as unknown if the quoted words are hers and contain a "don't know" phrase."""
    ev = field.evidence or ""
    return bool(ev) and contains(said, ev, pack) and any(contains(ev, p, pack) for p in pack.lexicon.dont_know)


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


def _status(name: str, field: Field, said: str, pack) -> Field:
    field = field.model_copy()
    if name in NUMERIC_FIELDS:
        _coerce_numeric(field, pack)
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
    v.village = _status("village", v.village, said, pack)
    v.households_visited = _status("households_visited", v.households_visited, said, pack)
    seen: set[tuple] = set()
    for entry in v.entries:
        for name in ENTRY_FIELDS:
            setattr(entry, name, _status(name, getattr(entry, name), said, pack))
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


def missing_or_uncertain(visit: Visit) -> list[str]:
    """Paths still to ask about, in asking order. Fields the worker declared unknown are not re-asked."""
    return [path for path, fld in _required(visit) if fld.status != "confirmed" and not _declared_unknown(fld)]


def is_complete(visit: Visit) -> bool:
    return all(fld.status == "confirmed" for _, fld in _required(visit))
