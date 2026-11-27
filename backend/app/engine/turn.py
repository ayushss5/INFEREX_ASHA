"""Rule-based interpretation of a reply to a question, a read-back, or a request for corrections."""

from app.engine.rules import apply_self_corrections
from app.lang.normalize import normalize
from app.lang.yesno import classify_short
from app.schemas import NUMERIC_FIELDS, REQUIRED, PatchOp, TurnResult, Visit


def _field_name(path: str) -> str:
    return path.split("/")[-1]


def _corrected(utterance: str, pack) -> str:
    """Latest self-correction wins inside replies too: "5, no, 6" → "6"."""
    return apply_self_corrections(normalize(utterance, pack), pack)


def _answer_value(field: str, utterance: str, pack):
    norm = _corrected(utterance, pack)
    tokens = norm.split()
    if field in NUMERIC_FIELDS:
        digits = [t for t in tokens if t.isdigit()]
        return int(digits[0]) if digits else None
    for choice in pack.lexicon.choices.get(field, []):
        if f" {normalize(choice, pack)} " in f" {norm} ":
            return choice
    fillers = {normalize(f, pack) for f in pack.lexicon.fillers}
    words = [t for t in tokens if t not in fillers]
    return " ".join(words) or None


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
            if i + 1 >= len(tokens):
                continue
            value = tokens[i + 1]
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
