"""Deterministic extraction using the patterns and lexicon in each language pack.

This is the demo-mode extractor. It handles the scripted scenarios and close paraphrases; it is not a
general language-understanding system and is labelled as rule-based in the UI.
"""

import re
import unicodedata

from app.engine.identity import _valid_name, looks_like_name
from app.lang.normalize import normalize
from app.schemas import NUMERIC_FIELDS, Entry, Field, Visit

RULE_CONFIDENCE = 0.9
_MAX_GAP_BEFORE_MARKER = 8
_MAX_GAP_AFTER_MARKER = 3


def new_visit(worker_id: str, language: str) -> Visit:
    return Visit(worker_id=worker_id, language=language)


def apply_self_corrections(text: str, pack) -> str:
    """Latest correction wins: "2 … नहीं सिर्फ 1 …" → the 2 becomes 1 and the restatement is dropped."""
    markers = {normalize(m, pack) for m in pack.lexicon.correction_markers}
    tokens = text.split()
    changed = True
    while changed:
        changed = False
        for m, tok in enumerate(tokens):
            if tok not in markers:
                continue
            before = [i for i in range(max(0, m - _MAX_GAP_BEFORE_MARKER), m) if tokens[i].isdigit()]
            after = [i for i in range(m + 1, min(len(tokens), m + 1 + _MAX_GAP_AFTER_MARKER)) if tokens[i].isdigit()]
            if not before or not after:
                continue
            a, b = before[-1], after[0]
            mid = tokens[a + 1 : m]
            tokens = tokens[:a] + tokens[b:] if not mid else tokens[:a] + [tokens[b]] + mid
            changed = True
            break
    return " ".join(tokens)


CASE_RESTORED = {"village", "person_name"}


def _restore_case(value: str, raw: str) -> str:
    """Normalisation casefolds Latin text; give names back the casing the worker used ("Rampur", not "rampur")."""
    match = re.search(re.escape(value), raw.replace("’", "'"), flags=re.IGNORECASE)
    return match.group(0) if match else value


def _field(value, evidence: str, name: str) -> Field:
    if value is not None and name in NUMERIC_FIELDS:
        value = int(value)
    elif isinstance(value, str) and name in CASE_RESTORED:
        value = _restore_case(value, evidence)
    return Field(value=value, evidence=evidence, confidence=RULE_CONFIDENCE, source="extracted")


def _clauses(transcript: str, pack) -> list[tuple[str, str]]:
    """(original clause, normalised + self-corrected clause) pairs."""
    out = []
    for raw in re.split(pack.rules.clauses_split, transcript):
        if raw.strip():
            out.append((raw.strip(), apply_self_corrections(normalize(raw, pack), pack)))
    return out


def _nfc(pattern: str) -> str:
    """Patterns are matched against NFC text; nukta letters (ড়, য়, ड़) must be in the same form."""
    return unicodedata.normalize("NFC", pattern)


def _first(patterns: list[str], clauses, group: str):
    for raw, norm in clauses:
        for pattern in patterns:
            if match := re.search(_nfc(pattern), norm):
                return match.group(group), raw
    return None, None


def _entry(rule, raw: str, norm: str, pack, visit: Visit) -> Entry | None:
    match = re.search(_nfc(rule.pattern), norm)
    if not match:
        return None
    values = {k: v for k, v in match.groupdict().items() if v is not None}
    if rule.type == "sick_referral" and pack.code in ("en", "bn"):
        # The possessive rule can match just the surname. Consider one adjacent word at the start of the clause.
        prefix = norm[:match.start("person_name")]
        name = prefix + values["person_name"]
        raw_words = raw.split(maxsplit=2)[:2]
        if (prefix.count(" ") == 1 and len(raw_words) == 2 and all(looks_like_name(word) for word in raw_words)
                and (pack.code == "bn" or all(word[0].isupper() for word in raw_words))
                and _valid_name(name.split(), visit, None, pack)):
            values["person_name"] = name
    for name, pattern in rule.optional.items():
        if opt := re.search(_nfc(pattern), norm):
            values[name] = opt.group(name)
    if "relation" in values:
        relations = {normalize(k, pack): v for k, v in pack.lexicon.relations.items()}
        values["relation"] = relations.get(values["relation"], values["relation"])
    return Entry(type=rule.type, **{name: _field(value, raw, name) for name, value in values.items()})


def extract_rules(transcript: str, pack, worker_id: str = "demo-asha-1") -> Visit:
    clauses = _clauses(transcript, pack)
    visit = new_visit(worker_id, pack.code)
    visit.transcript = [transcript]
    village, ev = _first(pack.rules.village, clauses, "village")
    if village:
        visit.village = _field(village, ev, "village")
    households, ev = _first(pack.rules.households, clauses, "n")
    if households:
        visit.households_visited = _field(households, ev, "households_visited")
    for raw, norm in clauses:
        for rule in pack.rules.entries:
            if entry := _entry(rule, raw, norm, pack, visit):
                visit.entries.append(entry)
    return visit
