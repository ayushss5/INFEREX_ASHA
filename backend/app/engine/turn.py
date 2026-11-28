"""Rule-based interpretation of a reply to a question, a read-back, or a request for corrections."""

import re

from app.engine.rules import apply_self_corrections
from app.engine.validate import relation_codes
from app.lang.normalize import normalize
from app.lang.yesno import classify_short
from app.schemas import NUMERIC_FIELDS, REQUIRED, SELF, PatchOp, TurnResult, Visit


def _field_name(path: str) -> str:
    return path.split("/")[-1]


def _corrected(utterance: str, pack) -> str:
    """Latest self-correction wins inside replies too: "5, no, 6" → "6"."""
    return apply_self_corrections(normalize(utterance, pack), pack)


NAME_LIKE = {"village", "person_name", "referred_to"}  # names of places, people and facilities
AGE_REPLACEMENT = re.compile(
    r"(?:actually |sorry )?(he is|she is|they are) (\d{1,3})(?: years? old)? not (\d{1,3})(?: years? old)?",
)


def explicit_age_correction(visit: Visit, utterance: str, pack) -> PatchOp | None:
    """Apply a replacement age when the old age and the only patient establish its target."""
    match = AGE_REPLACEMENT.fullmatch(normalize(utterance, pack)) if pack.code == "en" else None
    patients = [entry for entry in visit.entries if entry.type == "sick_referral"]
    if not match or len(patients) != 1:
        return None
    entry = patients[0]
    compatible_relations = {
        "he is": {"son", "husband", "father", "grandson"},
        "she is": {"daughter", "wife", "mother", "granddaughter", "daughter_in_law"},
        "they are": set(),
    }
    if entry.relation.status != "confirmed" or entry.relation.value not in {SELF, *compatible_relations[match[1]]}:
        return None
    age, previous_age = int(match[2]), int(match[3])
    if entry.age_years.status != "confirmed" or entry.age_years.value != previous_age or age == previous_age:
        return None
    return PatchOp(op="set", path=f"entries/{entry.id}/age_years", value=age, evidence=match[2])


def _answer_value(field: str, utterance: str, pack):
    """The value her reply gives for the field asked about, or None when the reply does not fit that field:
    "सात साल" (seven years) is an age, not a village or a number of houses."""
    norm = _corrected(utterance, pack)
    tokens = norm.split()
    if field == "relation":  # who is sick: exactly one relation named ("उनकी बेटी", "নিজে"), else not an answer
        codes = relation_codes(utterance, pack)
        return codes.pop() if len(codes) == 1 else None
    keywords = {normalize(k, pack): f for k, f in pack.lexicon.field_keywords.items()}
    named = {keywords[t] for t in tokens if t in keywords}   # fields her words point to ("साल" → age_years)
    if field in NUMERIC_FIELDS:
        digits = {t for t in tokens if t.isdigit()}
        if len(digits) != 1:                                   # no number, or two different ones ("दस बारह")
            return None
        if named & NUMERIC_FIELDS and field not in named:     # a number of something else
            return None
        if field not in named:
            qualifiers = pack.lexicon.fillers + pack.lexicon.hedges + pack.lexicon.number_hedges
            allowed = set(normalize(" ".join(qualifiers), pack).split())
            words = " ".join(t for t in tokens if not t.isdigit() and t not in allowed)
            prefixes = pack.lexicon.numeric_answer_prefixes.get(field, [])
            units = set(normalize(" ".join(pack.lexicon.unit_words.get(field, [])), pack).split())
            if words and words not in prefixes and not set(words.split()) <= units:
                return None
        return int(digits.pop())
    for choice in pack.lexicon.choices.get(field, []):
        if f" {normalize(choice, pack)} " in f" {norm} ":
            return choice
    if field in pack.lexicon.choices and field not in NAME_LIKE:   # a closed list (vaccines): one of them or nothing
        return None
    fillers = {normalize(f, pack) for f in pack.lexicon.fillers}
    words = [t for t in tokens if t not in fillers]
    if field in NAME_LIKE and (any(t.isdigit() for t in words) or named - {field}):
        return None
    if all(t.isdigit() or t in keywords for t in words):      # only numbers and field words: no symptom, no name
        return None
    return " ".join(words)


def _target_path(visit: Visit, field: str) -> str | None:
    if field in REQUIRED["visit"]:
        return field
    candidates = [e for e in visit.entries if field in REQUIRED[e.type] or getattr(e, field).value is not None]
    return f"entries/{candidates[0].id}/{field}" if len(candidates) == 1 else None


def parse_correction(visit: Visit, utterance: str, pack) -> list[PatchOp]:
    tokens = _corrected(utterance, pack).split()
    keywords = {normalize(k, pack): f for k, f in pack.lexicon.field_keywords.items()}
    numbers = [i for i, t in enumerate(tokens) if t.isdigit()]
    ops: dict[str, PatchOp] = {}
    for i, tok in enumerate(tokens):
        field = keywords.get(tok)
        if not field or field in {_field_name(p) for p in ops}:
            continue
        path = _target_path(visit, field)
        if path is None:
            continue
        if field in NUMERIC_FIELDS:
            if not numbers:
                continue
            value = int(tokens[min(numbers, key=lambda n: (abs(n - i), n < i))])
        else:
            remaining = tokens[i + 1 :]
            # A keyword in a longer sentence does not identify the replacement value.
            if len(remaining) != 1 or remaining[0] in keywords or remaining[0].isdigit():
                continue
            value = remaining[0]
        ops[path] = PatchOp(op="set", path=path, value=value, evidence=utterance)
    return list(ops.values())


def interpret_turn_rules(visit: Visit, utterance: str, expecting: dict, pack) -> TurnResult:
    reply = classify_short(utterance, pack)
    kind = expecting.get("kind")
    if kind == "answer":
        path = expecting["path"]
        if reply == "dont_know":
            return TurnResult(intent="dont_know", ops=[PatchOp(op="set", path=path, value=None, evidence=utterance)])
        if reply in {"yes", "no"}:
            return TurnResult(intent="unclear")
        value = _answer_value(_field_name(path), utterance, pack)
        if value is None or (reply == "unclear" and not normalize(utterance, pack)):
            return TurnResult(intent="unclear")
        return TurnResult(intent="answer", ops=[PatchOp(op="set", path=path, value=value, evidence=utterance)])
    if kind == "confirm":
        if reply == "yes":
            return TurnResult(intent="confirm")
        if reply == "no":
            return TurnResult(intent="deny")
        if reply == "other":
            ops = parse_correction(visit, utterance, pack)
            return TurnResult(intent="correct", ops=ops) if ops else TurnResult(intent="unclear")
        return TurnResult(intent="unclear")
    ops = parse_correction(visit, utterance, pack)
    return TurnResult(intent="correct", ops=ops) if ops else TurnResult(intent="unclear")
