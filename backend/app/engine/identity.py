"""Resolve who the worker means without turning a similar name into a patient identity."""

import re
import unicodedata

from app.lang.normalize import normalize
from app.schemas import Entry, RELATIONS, Visit

# Short answers can be code-mixed even when a visit has a selected language.
SELF_ANSWERS = {
    "he himself", "she herself", "himself", "herself", "the same person", "same person", "self",
    "वही", "वह खुद", "वे खुद", "खुद", "स्वयं", "ওঁই", "তিনি নিজে", "নিজে", "নিজেই",
}
NAME_PREFIXES = ("the patient is ", "it is ")
NAME_SUFFIXES = (
    " himself", " herself", " is sick", " is unwell", " hi bimar hai", " khud",
    " खुद", " स्वयं", " ही बीमार है", " खुद बीमार है", " নিজে", " নিজেই", " নিজেই অসুস্থ", " নিজে অসুস্থ",
)
CLAUSE = re.compile(r"[^.!?।]+[.!?।]?")
PRONOUN_SUBJECT = re.compile(r"^(he|she|they) (?:is|are|has|have|had|was|were)\b")
NAME_INTRODUCTIONS = ("his name is ", "her name is ", "their name is ", "the patient is ", "i visited ", "i spoke to ")
LINKED_PREDICATE = re.compile(r"^(?:is|are|has|have|had|was|were)\b")
SYMPTOM_PREDICATE = re.compile(
    r"^(?:(?:he|she|they) )?(?:has|have|had|is experiencing|is suffering from|are suffering from) (?:a |an )?"
)


def entry_for_path(visit: Visit, path: str) -> Entry | None:
    parts = path.split("/")
    if len(parts) != 3 or parts[0] != "entries":
        return None
    return next((entry for entry in visit.entries if entry.id == parts[1] and entry.type == "sick_referral"), None)


def self_answer(visit: Visit, entry: Entry, text: str, pack) -> bool:
    """Accept an exact contextual reply. A first-name answer must identify a unique entry."""
    if not entry.person_name.value:
        return False
    text = normalize(text, pack)
    if text in SELF_ANSWERS:
        return True
    name = normalize(str(entry.person_name.value), pack)
    if not name:
        return False
    aliases = {name}
    first = name.split()[0]
    if not any(other.id != entry.id and other.person_name.value
               and (normalize(str(other.person_name.value), pack).split() or [""])[0] == first
               for other in visit.entries):
        aliases.add(first)
    for alias in aliases:
        if text == alias or any(text == prefix + alias for prefix in NAME_PREFIXES):
            return True
        if any(text == alias + suffix for suffix in NAME_SUFFIXES):
            return True
    return False


def looks_like_name(text: str) -> bool:
    return any(ch.isalpha() for ch in text) and all(
        ch in " '-’." or unicodedata.category(ch)[0] in "LM" for ch in text
    )


def _close_spelling(first: str, second: str) -> bool:
    if abs(len(first) - len(second)) > 2:
        return False
    costs = list(range(len(second) + 1))
    for index, char in enumerate(first, 1):
        row = [index]
        for col, other in enumerate(second, 1):
            row.append(min(row[-1] + 1, costs[col] + 1, costs[col - 1] + (char != other)))
        costs = row
    return costs[-1] <= (1 if min(len(first), len(second)) < 6 else 2)


def spelling_candidate(visit: Visit, entry: Entry, text: str, pack) -> str | None:
    """Offer a check only for a close full name with the same surname."""
    name = str(entry.person_name.value or "")
    candidate = " ".join(text.strip(" .!?।\t\n").split())
    if len(candidate) > 60 or not looks_like_name(candidate) or not looks_like_name(name):
        return None
    old, new = normalize(name, pack).split(), normalize(candidate, pack).split()
    if len(old) < 2 or len(old) != len(new) or old[1:] != new[1:] or old[0] == new[0]:
        return None
    if not _close_spelling(old[0], new[0]):
        return None
    for other in visit.entries:
        if other.id == entry.id or not other.person_name.value:
            continue
        parts = normalize(str(other.person_name.value), pack).split()
        if parts and (parts[0] == new[0] or (parts[1:] == new[1:] and _close_spelling(parts[0], new[0]))):
            return None
    return candidate


def explicit_patient_evidence(visit: Visit, entry: Entry, pack) -> str | None:
    """Ground an English pronoun only in a nearby, unambiguous named introduction."""
    if pack.code != "en" or not visit.transcript:
        return None
    name, symptom = entry.person_name, entry.symptoms
    if name.status != "confirmed" or symptom.status != "confirmed" or not name.value or not symptom.value:
        return None
    if any(other.id != entry.id and other.type == "sick_referral" for other in visit.entries):
        return None
    text = visit.transcript[0]
    named = normalize(str(name.value), pack)
    symptom_words = normalize(str(symptom.value), pack).removeprefix("a ").removeprefix("an ")
    if not named or not symptom_words:
        return None
    intros = {prefix + named for prefix in NAME_INTRODUCTIONS}
    intros |= {f"i visited {named} today", f"today i visited {named}"}
    clauses = list(CLAUSE.finditer(text))
    relation_words = {normalize(word, pack) for word, code in pack.lexicon.relations.items() if code in RELATIONS}
    for previous, current in zip(clauses, clauses[1:]):
        intro = normalize(previous[0], pack)
        if intro not in intros and not (intro.startswith("i visited ") and
                                      intro.endswith((" and spoke to " + named, " and met " + named))):
            continue
        clause = normalize(current[0], pack)
        if not (subject := PRONOUN_SUBJECT.match(clause)):
            continue
        for part in re.split(r"\b(?:and|but)\b", clause):
            part = part.strip()
            linked = PRONOUN_SUBJECT.match(part)
            if not ((linked and linked[1] == subject[1]) or LINKED_PREDICATE.match(part)):
                break
            if any(f" {word} " in f" {part} " for word in relation_words):
                break
            predicate = SYMPTOM_PREDICATE.match(part)
            if predicate and f"{part[predicate.end():]} ".startswith(f"{symptom_words} "):
                return text[previous.start():current.end()].strip()
    return None


def grounded_self_reply(visit: Visit, entry: Entry, evidence: str, pack) -> bool:
    return any(normalize(utterance, pack) == normalize(evidence, pack) and self_answer(visit, entry, utterance, pack)
               for utterance in visit.transcript[1:])
