"""Score one extraction against a hand-labelled expectation.

expected: {"village": v|None, "households_visited": n|None, "entries": [{"type": t, <field>: value, ...}]}
  - a None value means "the worker did not say this" → any value extracted for it is a hallucination
  - entry fields not listed are expected to be empty
actual: a Visit as JSON (fields are {"value": ...}), or None when the model produced no valid output.
"""

ENTRY_FIELDS = ["person_name", "relation", "age_years", "vaccine", "count", "symptoms", "duration_days", "referred_to"]


def _val(field) -> object:
    v = field.get("value") if isinstance(field, dict) else field
    return None if v in ("", None) else v


def _confirmed(field) -> bool:
    """A value nothing has checked (raw model output) counts as accepted; validated values carry a status."""
    return not isinstance(field, dict) or field.get("status", "confirmed") == "confirmed"


def _same(a, b) -> bool:
    return str(a).casefold().strip() == str(b).casefold().strip()


def score(expected: dict, actual: dict | None) -> dict:
    out = {"json_valid": actual is not None, "fields_expected": 0, "fields_correct": 0, "hallucinated": 0,
           "hallucinated_confirmed": 0, "wrong": 0}
    actual = actual or {"entries": []}

    def hallucinated(field):
        out["hallucinated"] += 1
        out["hallucinated_confirmed"] += _confirmed(field)

    def check(exp, field):
        got = _val(field)
        out["fields_expected"] += 1
        if exp is None:
            if got is None:
                out["fields_correct"] += 1
            else:
                hallucinated(field)
        elif got is not None:
            if _same(exp, got):
                out["fields_correct"] += 1
            else:
                out["wrong"] += 1

    for name in ("village", "households_visited"):
        check(expected.get(name), actual.get(name, {}))

    remaining = list(actual.get("entries", []))
    for exp_entry in expected.get("entries", []):
        match = next((e for e in remaining if e.get("type") == exp_entry["type"]), None)
        if match is None:
            out["fields_expected"] += len([k for k in exp_entry if k != "type"])
            continue
        remaining.remove(match)
        for f in ENTRY_FIELDS:
            field = match.get(f, {})
            if f in exp_entry:
                check(exp_entry[f], field)
            elif _val(field) is not None:
                hallucinated(field)
    for extra in remaining:
        for f in ENTRY_FIELDS:
            if _val(extra.get(f, {})) is not None:
                hallucinated(extra[f])
    return out
