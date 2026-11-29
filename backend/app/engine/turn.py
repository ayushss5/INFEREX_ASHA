"""Rule-based interpretation of a reply to a question, a read-back, or a request for corrections."""

import re

from app.engine.answers import ALTERNATIVES, duration_answer, duration_spans, other_time_unit
from app.engine.identity import NEGATIONS
from app.engine.rules import apply_self_corrections
from app.engine.validate import AGE_OTHER_UNITS, _bare_relation, _hedge_spans, relation_codes, required_fields
from app.lang.normalize import contains, normalize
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
AGE_ANSWERS = {
    "en": re.compile(r"(\d{1,3})(?: years?(?: old)?)?"),
    "hi": re.compile(r"(\d{1,3})(?: साल| वर्ष)?"),
    "bn": re.compile(r"(\d{1,3})(?: বছর)?"),
}


def explicit_age_answer(path: str, utterance: str, pack) -> PatchOp | None:
    """Resolve a literal answer to the open age question without involving Gemma."""
    pattern = AGE_ANSWERS.get(pack.code)
    if not path.endswith("/age_years") or not pattern:
        return None
    if utterance.rstrip().endswith("?") or re.search(r"[-−–]\s*\d", utterance):
        return None
    match = pattern.fullmatch(normalize(utterance, pack))
    if match:
        return PatchOp(op="set", path=path, value=int(match[1]), evidence=utterance)


def explicit_duration_answer(path: str, utterance: str, pack) -> PatchOp | None:
    """A literal answer to the open duration question ("Three days.", "Since yesterday.", "कल से", "এক সপ্তাহ") as a
    number of days, without involving Gemma. Her words are kept as the evidence ("since yesterday", not "1")."""
    if not path.endswith("/duration_days"):
        return None
    days = duration_answer(utterance, pack)
    return None if days is None else PatchOp(op="set", path=path, value=days, evidence=utterance)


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


def _marked(tokens: list[str], span, pack) -> bool:
    """A duration word right before or after it: "for two years", "दो साल से", "দুই বছর ধরে"."""
    markers = {t for w in pack.lexicon.duration_markers for t in normalize(w, pack).split()}
    return bool(markers & set(tokens[max(0, span.start - 1):span.start] + tokens[span.end:span.end + 1]))


def _years_only(span) -> bool:
    return bool(span.parts) and all(unit == "year" for _, unit in span.parts)


def explicit_duration_correction(visit: Visit, utterance: str, pack) -> PatchOp | None:
    """A changed illness duration at the read-back, decided without Gemma: "No, it has been two months.", "नहीं, दो
    साल से", "না, দুই মাস ধরে", "Not three days, two weeks".

    Her words hold one duration (or two, one rejected: the one read back), and nothing but the words that may surround
    one: no, sorry, actually, "it has been", "से". A number of years needs a duration word with it ("दो साल से"): "नहीं,
    आठ साल" is more likely an age, which explicit_numeric_correction reads. Several patients: the reply names one."""
    if utterance.rstrip().endswith("?") or classify_short(utterance, pack) != "other":
        return None
    tokens = normalize(utterance, pack).split()
    spans = duration_spans(tokens, pack)
    if not 1 <= len(spans) <= 2 or any(_years_only(sp) and not _marked(tokens, sp, pack) for sp in spans):
        return None
    lex = pack.lexicon
    around = set(normalize(" ".join(lex.duration_words + lex.fillers + lex.correction_markers + lex.yes + lex.no
                                    + lex.duration_joiners + lex.duration_markers), pack).split()) | NEGATIONS
    covered = {i for sp in spans for i in range(sp.start, sp.end)}
    if any(t not in around or t in ALTERNATIVES for i, t in enumerate(tokens) if i not in covered):
        return None   # "two or three months", a name, another field: Gemma reads it, validation checks it
    target = _numeric_target(visit, "duration_days", utterance, pack)
    if target is None:
        return None
    path, current = target
    reply_no = {normalize(w, pack) for w in lex.no}
    negated = {sp for sp in spans for i in (sp.start - 1, sp.end)
               if 0 <= i < len(tokens) and tokens[i] in NEGATIONS and not (i == 0 and tokens[i] in reply_no)}
    if len(spans) == 1:
        if negated:
            return None   # "not two months": rejected, nothing given instead
        chosen = spans[0]
    else:
        others = [sp for sp in spans if sp.value != current]
        if not negated or len(others) != 1 or others[0] in negated:
            return None
        chosen = others[0]
    if chosen.value == current:
        return None
    evidence = utterance if len(spans) == 1 else " ".join(tokens[chosen.start:chosen.end])
    return PatchOp(op="set", path=path, value=chosen.value, evidence=evidence)


def _numeric_target(visit: Visit, field: str, utterance: str, pack) -> tuple[str, object] | None:
    """(path, current value) of the one record a numeric field can mean: the visit's houses, the only patient's age, or
    the patient the reply names ("Priya is 32"). None when several patients could be meant."""
    if field in REQUIRED["visit"]:
        return field, getattr(visit, field).value
    entries = [e for e in visit.entries if field in required_fields(e) or getattr(e, field).value is not None]
    if len(entries) > 1:
        entries = [e for e in entries if any(getattr(e, f).value is not None and contains(utterance, str(getattr(e, f).value), pack)
                                             for f in ("patient_name", "person_name"))]
    if len(entries) != 1:
        return None
    return f"entries/{entries[0].id}/{field}", getattr(entries[0], field).value


def explicit_numeric_correction(visit: Visit, utterance: str, pack) -> PatchOp | None:
    """A correction of one number at the read-back, decided without Gemma when her words leave no doubt: "नहीं, घर नौ
    थे", "No, I visited nine houses", "আট নয়টা বাড়ি" (nine houses), "Nine houses, not eight", "हाँ, लेकिन उम्र आठ साल है".

    She names exactly one numeric field ("घर", "houses", "বাড়ি"; "उम्र"/"साल", "years"; "दिन", "days") and gives exactly
    one new number: the only number, or, with a negation, the one that is not the current value ("आठ नहीं, नौ"). Two
    fields, two new numbers ("nine or ten"), a rejected number that is not the one read back ("not nine" when 8 was
    read back), a number she only rejects ("not nine"), another unit ("nine months") or a patient she does not name
    among several: None, and the reply goes to Gemma, whose answer validation checks."""
    if utterance.rstrip().endswith("?") or classify_short(utterance, pack) != "other":
        return None
    # numbers as said, without collapsing "X, no, Y" first: the number she rejects must be the one on record
    tokens = normalize(utterance, pack).split()
    keywords = {normalize(k, pack): f for k, f in pack.lexicon.field_keywords.items()}
    named = {keywords[t] for t in tokens if t in keywords}
    if len(named) != 1 or not named <= NUMERIC_FIELDS:
        return None
    field = named.pop()
    if field == "age_years" and AGE_OTHER_UNITS.intersection(tokens) or field == "duration_days" and other_time_unit(utterance, pack):
        return None
    if field == "age_years" and any(_marked(tokens, sp, pack) for sp in duration_spans(tokens, pack)):
        return None   # "नहीं, दो साल से": how long she has been ill, not her age
    if _hedge_spans(tokens, pack):
        return None   # "शायद नौ घर": unsure, so validation would only ask again
    target = _numeric_target(visit, field, utterance, pack)
    if target is None:
        return None
    path, current = target
    reply_no = {normalize(w, pack) for w in pack.lexicon.no}
    at = [i for i, t in enumerate(tokens) if t.isdigit()]
    numbers = {int(tokens[i]) for i in at}
    negated = [i for i, t in enumerate(tokens) if t in NEGATIONS and not (i == 0 and t in reply_no)]   # "No, …" is the reply
    if len(numbers) == 1:
        value = numbers.pop()
        if any(abs(i - n) == 1 for i in at for n in negated):   # "not nine", "नौ नहीं": rejected, nothing given instead
            return None
    elif len(numbers) == 2 and negated and current in numbers:
        value = (numbers - {current}).pop()
    else:
        return None
    if value == current:
        return None
    evidence = utterance if len(at) == 1 else str(value)   # the quote must hold the new number and not the rejected one
    return PatchOp(op="set", path=path, value=value, evidence=evidence)


def _answer_value(field: str, utterance: str, pack):
    """The value her reply gives for the field asked about, or None when the reply does not fit that field:
    "सात साल" (seven years) is an age, not a village or a number of houses."""
    norm = _corrected(utterance, pack)
    tokens = norm.split()
    if field == "relation":  # who is sick: exactly one relation named ("उनकी बेटी", "নিজে"), else not an answer
        if code := _bare_relation(utterance, pack):
            return code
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
