"""Programme knowledge: which facts an ASHA home visit records for each programme, from official GoI documents.

Loaded from programs.json (every rule names its source, page and quote). The backend uses it to decide what is
required and what to ask; it is never put into the Gemma prompt and never used to diagnose or decide eligibility.
"""

import json
from pathlib import Path

_DATA = json.loads((Path(__file__).with_name("programs.json")).read_text(encoding="utf-8"))

SOURCES: dict[str, dict] = _DATA["sources"]
PROGRAMS: list[dict] = _DATA["programs"]
PROGRAM_FOR_TYPE: dict[str, dict] = {p["entry_type"]: p for p in PROGRAMS}
# fields with a fixed set of answers ("home" / "facility", "yes" / "no"), from the rules that define them
CHOICE_FIELDS: dict[str, tuple[str, ...]] = {
    name: tuple(spec["choices"]) for p in PROGRAMS for name, spec in p["fields"].items() if "choices" in spec
}
# not a programme rule: whether she referred a sick patient (app/schemas.py), answered yes or no like the fields above
CHOICE_FIELDS["referred"] = ("yes", "no")
PROGRAM_RANGES: dict[str, tuple[int, int]] = {name: tuple(r) for p in PROGRAMS for name, r in p["ranges"].items()}


def _present(field) -> bool:
    return field.value is not None


def required_for(entry) -> list[str]:
    """The fields this entry needs, in asking order: the programme's required fields, then any that the record
    itself makes necessary (a reported danger sign makes the referral required)."""
    program = PROGRAM_FOR_TYPE.get(entry.type)
    if program is None:
        return []
    fields = list(program["required_fields"])
    for rule in program["require_if"]:
        if _present(getattr(entry, rule["if_present"])):
            fields += [name for name in rule["then"] if name not in fields]
    return fields
