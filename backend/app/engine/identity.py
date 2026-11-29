"""Resolve who the worker means without turning a similar name into a patient identity."""

import re
import unicodedata

from app.lang.normalize import normalize, occurrences, surface_tokens
from app.lang.yesno import classify_short
from app.schemas import Entry, PatchOp, RELATIONS, SELF, Visit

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
GENERIC_PERSON_NAMES = {"patient", "the patient", "a patient", "unknown patient", "someone"}
NEGATIONS = {"not", "no", "never", "नहीं", "नही", "না", "নেই", "নয়"}


def relation_words(pack) -> dict[str, str]:
    """The pack's words for relations, plus a possessive with a word that is a relation only after one ("मेरा भाई",
    "আমার ভাই"; "রহিম ভাই" alone is a name with an honorific, not Rahim's brother)."""
    lex = pack.lexicon
    words = dict(lex.relations)
    for possessive in lex.own_possessives + lex.other_possessives:
        words.update({f"{possessive} {word}": code for word, code in lex.bare_relations.items()})
    return words


def relation_codes(text: str, pack) -> set[str]:
    """The relations a text names, by the pack's words for them, also inflected ("उनकी बेटी", "মেয়ের" → daughter).
    A word inside a longer one counts once: "daughter in law" is daughter_in_law, not also daughter."""
    tokens = normalize(text, pack).split()
    spans = []
    for word, code in relation_words(pack).items():
        phrase = normalize(word, pack).split()
        spans += [(i, i + len(phrase), code) for i in occurrences(tokens, phrase, pack)]
    return {c for s, e, c in spans if not any(s2 <= s and e <= e2 and (s2, e2) != (s, e) for s2, e2, _ in spans)}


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


def _phrases(items, pack) -> list[list[str]]:
    return sorted((p for p in (normalize(x, pack).split() for x in items) if p), key=len, reverse=True)


def _found(tokens: list[str], phrases: list[list[str]], pack) -> bool:
    return any(occurrences(tokens, phrase, pack) for phrase in phrases)


def named_subject_evidence(visit: Visit, entry: Entry, pack) -> str | None:
    """The report makes the named person the subject of the illness: "Rahul is unwell", "Rahul has had a fever",
    "राहुल को तीन दिन से बुखार है", "রাহুলের জ্বর". Then the named person is the patient, and the clause is the evidence.

    Not when the name only identifies a household or a relative: "Ramesh ji's son has a fever", "रमेश जी के घर में
    बुखार है", "রহিমের বাড়িতে কারও জ্বর". Between the name and the symptom only a duration or a word like "high" may
    stand, so a misheard relation word ("রহিম ভাইয়ের মেজের জ্বর") is never skipped over. Those still get the question."""
    lex = pack.lexicon
    name, symptom = entry.person_name, entry.symptoms
    if not visit.transcript or name.status != "confirmed" or not name.value:
        return None
    named = normalize(str(name.value), pack).split()
    symptom_words = normalize(str(symptom.value), pack).split() if symptom.status == "confirmed" and symptom.value else []
    states = _phrases(lex.illness_states, pack)
    markers = [normalize(m, pack).split() for m in lex.symptom_markers]
    possessives = set(normalize(" ".join(lex.own_possessives + lex.other_possessives), pack).split())
    someone = _phrases(lex.someone_words, pack)
    neutral = set(normalize(" ".join([*lex.duration_units, *lex.time_units, *lex.duration_words, *lex.duration_phrases,
                                      *lex.duration_today, *lex.duration_fractions, *lex.duration_half_before,
                                      *lex.fillers, *lex.symptom_qualifiers]), pack).split())

    for clause in CLAUSE.finditer(visit.transcript[0]):
        tokens = normalize(clause[0], pack).split()
        for at in occurrences(tokens, named, pack):
            # right before the name: "my son Rahul", "not Rahul", "someone other than": not a plain subject. Further back
            # is another sentence when speech recognition gave no punctuation ("…बारह घर गई राहुल को बुखार है").
            near, after = tokens[max(0, at - 2):at], tokens[at + len(named):]
            if ((possessives | NEGATIONS) & set(near) or _found(near, someone, pack)
                    or relation_codes(" ".join(near), pack) - {SELF}):
                continue
            if any(after[:len(state)] == state for state in states):
                return clause[0].strip()
            for marker in markers if symptom_words else []:
                if after[:len(marker)] != marker:
                    continue
                rest = after[len(marker):]
                window = rest[:lex.symptom_window] if lex.symptom_window else rest
                found = occurrences(window, symptom_words, pack) or occurrences(window, symptom_words[:1], pack)
                if found and all(t.isdigit() or t in neutral for t in window[:found[0]]):
                    return clause[0].strip()
    return None


def named_as_relative(visit: Visit, entry: Entry, pack) -> bool:
    """The report gives the named person right after their own relation word: "Ramesh ji's son Rahul", "his daughter
    Priya", "रमेश जी के बेटे राहुल", "রমেশ জির ছেলে রাহুল". Then the name is the patient's own (the son is Rahul), not the
    person the relation refers to. Only the entry's own relation counts: in "I visited mother Sita. Her son has a
    fever", Sita is still the named person."""
    if not visit.transcript or entry.relation.value in (None, SELF) or not entry.person_name.value:
        return False
    named = normalize(str(entry.person_name.value), pack).split()
    words = [w for w in (normalize(word, pack).split() for word, code in relation_words(pack).items()
                         if code == entry.relation.value) if w]
    for clause in CLAUSE.finditer(visit.transcript[0]):
        tokens = normalize(clause[0], pack).split()
        for at in occurrences(tokens, named, pack):
            before = tokens[:at]
            if any(len(before) >= len(w) and occurrences(before[-len(w):], w, pack) for w in words):
                return True
    return False


# --- short answers about who the patient is: "Rahul.", "My mother Sita.", "Sorry, I meant Rohit." ---

SLOT = re.compile(r"\{(name|relation|old|new)\}")
NAME = r"[^ ]+(?: [^ ]+){0,2}?"   # one to three words, as few as the rest of the template allows


def _compile(template: str, pack, groups: dict[str, str]) -> re.Pattern | None:
    parts, out = SLOT.split(template), []
    for i, part in enumerate(parts):
        if i % 2:
            if part not in groups:
                return None
            out.append(groups[part])
        elif literal := normalize(part, pack):
            out.append(re.escape(literal))
    return re.compile(" ".join(out)) if out else None


def _core(text: str, pack) -> tuple[list[str], int]:
    """The reply's words without fillers at either end, and how many were dropped at the start."""
    tokens = normalize(text, pack).split()
    fillers = {normalize(f, pack) for f in pack.lexicon.fillers}
    lead = 0
    while lead < len(tokens) and tokens[lead] in fillers:
        lead += 1
    end = len(tokens)
    while end > lead and tokens[end - 1] in fillers:
        end -= 1
    return tokens[lead:end], lead


def _stopwords(pack) -> set[str]:
    lex = pack.lexicon
    words = [*lex.yes, *lex.no, *lex.fillers, *lex.dont_know, *lex.hedges, *lex.correction_markers, *lex.not_names,
             *lex.own_possessives, *lex.other_possessives, *lex.household_words, *lex.someone_words, *lex.relations,
             *lex.bare_relations, *lex.field_keywords, *lex.choices.get("referred_to", []), *lex.facility_words,
             *lex.duration_units, *lex.time_units, *lex.term_variants.values(), *GENERIC_PERSON_NAMES]
    stop = set(normalize(" ".join(words), pack).split())
    return stop - set(normalize(" ".join(lex.honorifics), pack).split())


def _valid_name(tokens: list[str], visit: Visit, entry: Entry | None, pack) -> bool:
    """Words that can be a person's name here: letters only, not a pronoun, relation, yes/no, symptom or place word,
    and not the village, symptom or facility already recorded."""
    honorifics = set(normalize(" ".join(pack.lexicon.honorifics), pack).split())
    if not 1 <= len(tokens) <= 3 or all(t in honorifics for t in tokens):
        return False
    stop = _stopwords(pack)
    if any(t in stop or t.endswith("'s") or not looks_like_name(t) for t in tokens):
        return False
    taken = [visit.village] + ([entry.symptoms, entry.referred_to] if entry else [])
    generic = {normalize(pack.prompts["who.unknown"], pack)}
    return " ".join(tokens) not in generic | {normalize(str(f.value), pack) for f in taken if f.value is not None}


def _name_at(match: re.Match, group: str, core: list[str], lead: int, text: str, visit: Visit, entry: Entry | None,
             pack) -> str | None:
    """The name a template slot matched, copied as she wrote it ("Rahul", not "rahul"), if it can be a name."""
    start = " ".join(core)[:match.start(group)].count(" ")
    tokens = core[start:start + match[group].count(" ") + 1]
    if not _valid_name(tokens, visit, entry, pack):
        return None
    surface, normal = surface_tokens(text), normalize(text, pack).split()
    if len(surface) != len(normal):   # a term was merged ("पी एच सी" → PHC): keep the normalised words
        return " ".join(tokens)
    return " ".join(surface[lead + start:lead + start + len(tokens)])


def _relation_phrases(pack, possessives: list[str], bare: bool) -> dict[str, str]:
    """Normalised "possessive + relation" phrases ("my mother", "मेरी माँ", "আমার ভাই") → relation code; with bare, the
    pack's relation words on their own too ("son", "बेटा")."""
    lex = pack.lexicon
    all_possessives = {normalize(p, pack) for p in lex.own_possessives + lex.other_possessives}
    wanted = [normalize(p, pack) for p in possessives]
    out = {}
    for word, code in {**lex.relations, **lex.bare_relations}.items():
        phrase = normalize(word, pack)
        if code == SELF or not phrase:
            continue
        if phrase.split()[0] in all_possessives:     # already has its possessive ("আমার ভাই" in a pack's relations)
            if phrase.split()[0] in wanted:
                out[phrase] = code
            continue
        out.update({f"{p} {phrase}": code for p in wanted})
        if bare and word in lex.relations:
            out[phrase] = code
    return out


def parse_name_reply(visit: Visit, entry: Entry, text: str, pack, possessives: list[str], *,
                     bare: bool = False) -> tuple[str, str | None] | None:
    """A reply that gives a name, and the relation it states if any: "Rahul." → (Rahul, None); "The patient's name is
    Rahul." → (Rahul, None); "My son Rahul." / "Rahul, my brother." → (Rahul, son / brother). Only relations after one of
    the given possessives count. Anything else (a sentence, a number, "Ramesh ji's son") is not read here: None."""
    if text.rstrip().endswith("?") or classify_short(text, pack) in ("yes", "no", "dont_know"):
        return None
    core, lead = _core(text, pack)
    joined = " ".join(core)
    phrases = _relation_phrases(pack, possessives, bare)
    if phrases:
        relation = "|".join(re.escape(p) for p in sorted(phrases, key=len, reverse=True))
        for template in pack.lexicon.relation_replies:
            pattern = _compile(template, pack, {"name": f"(?P<name>{NAME})", "relation": f"(?P<relation>{relation})"})
            if pattern and (m := pattern.fullmatch(joined)) and (name := _name_at(m, "name", core, lead, text, visit, entry, pack)):
                return name, phrases[m["relation"]]
    for template in pack.lexicon.name_replies:
        pattern = _compile(template, pack, {"name": f"(?P<name>{NAME})"})
        if pattern and (m := pattern.fullmatch(joined)) and (name := _name_at(m, "name", core, lead, text, visit, entry, pack)):
            return name, None
    return None


def _set(entry: Entry, field: str, value, evidence: str | None) -> PatchOp:
    return PatchOp(op="set", path=f"entries/{entry.id}/{field}", value=value, evidence=evidence)


def name_answer(visit: Visit, entry: Entry, text: str, pack) -> list[PatchOp] | None:
    """Her answer to "what is the patient's name?".

    A name alone is the patient, so the relation is self ("Rahul." → Rahul, self), unless a relation is already on record
    ("someone's son"): then it is the patient's own name and the relation stays. A name with her own relation ("my
    mother Sita") is that relative of hers: patient_name Sita, relation mother, and no other named person."""
    reply = parse_name_reply(visit, entry, text, pack, pack.lexicon.own_possessives)
    if reply is None:
        return None
    name, code = reply
    stated = entry.relation.value not in (None, SELF)
    if code is None and not stated:
        ops = [_set(entry, "person_name", name, text), _set(entry, "relation", SELF, text)]
        return ops + ([_set(entry, "patient_name", None, None)] if entry.patient_name.value is not None else [])
    if code is None:
        return [_set(entry, "patient_name", name, text)]
    ops = [_set(entry, "patient_name", name, text), _set(entry, "relation", code, text)]
    return ops + ([_set(entry, "person_name", None, None)] if entry.person_name.value is not None else [])


def relative_answer(visit: Visit, entry: Entry, text: str, pack) -> list[PatchOp] | None:
    """Her answer to "is {person_name} the one who is unwell, or someone else?" that names the relative: "His son Amit",
    "उनका बेटा अमित", "ওঁর ছেলে অমিত" → relation son, patient_name Amit. Her own relatives ("my son") are not read here:
    the question was about {person_name}'s family."""
    reply = parse_name_reply(visit, entry, text, pack, pack.lexicon.other_possessives, bare=True)
    if reply is None or reply[1] is None:
        return None
    name, code = reply
    return [_set(entry, "relation", code, text), _set(entry, "patient_name", name, text)]


def _shown_name(entry: Entry) -> str:
    """The field that holds the patient's name: their own (a relative of someone named), or the named person's."""
    return "patient_name" if entry.patient_name.value is not None and entry.relation.value != SELF else "person_name"


def _correction(visit: Visit, text: str, pack, *, any_old: bool = False) -> tuple[list[tuple[Entry, str]], str] | None:
    """(the names to change, the new name) for "Sorry, I meant Rohit", "Not Priya, Pooja", "नाम रोहित है". Without the old
    name it must be the only patient; with it, the old name must be a patient's (any_old: any name, for checking a
    correction already applied)."""
    patients = [e for e in visit.entries if e.type == "sick_referral"]
    if not patients or text.rstrip().endswith("?") or classify_short(text, pack) in ("yes", "no", "dont_know"):
        return None
    core, lead = _core(text, pack)
    joined = " ".join(core)
    for loose, templates in ((False, pack.lexicon.name_corrections), (True, pack.lexicon.loose_name_corrections)):
        for template in templates:
            pattern = _compile(template, pack, {"old": f"(?P<old>{NAME})", "new": f"(?P<new>{NAME})"})
            if not pattern or not (m := pattern.fullmatch(joined)):
                continue
            if "old" in pattern.groupindex and not any_old:
                old = m["old"]
                own = [(e, "patient_name") for e in patients
                       if e.patient_name.value is not None and normalize(str(e.patient_name.value), pack) == old]
                named = [(e, "person_name") for e in patients
                         if e.person_name.value is not None and normalize(str(e.person_name.value), pack) == old]
                targets = own if own and not named else named if named and not own else []
            elif len(patients) == 1 or any_old:   # a correction changes a name already given
                targets = [(e, f) for e in patients if getattr(e, f := _shown_name(e)).value is not None]
            else:
                targets = []
            if not targets:
                continue
            new = _name_at(m, "new", core, lead, text, visit, targets[0][0], pack)
            if new is None or (loose and not all(word[:1].isupper() for word in new.split())):
                continue
            return targets, new
    return None


def name_correction(visit: Visit, text: str, pack) -> list[PatchOp] | None:
    """Change a patient's name in place ("Sorry, I meant Rohit." → Rahul becomes Rohit). Every other field is kept,
    and no patient is added. A named person who is the patient keeps relation self, now grounded in this reply."""
    found = _correction(visit, text, pack)
    if found is None:
        return None
    targets, new = found
    if any(normalize(str(getattr(e, f).value), pack) == normalize(new, pack) for e, f in targets):
        return None
    ops = []
    for entry, field in targets:
        ops.append(_set(entry, field, new, text))
        if field == "person_name" and entry.relation.value == SELF:
            ops.append(_set(entry, "relation", SELF, text))
    return ops


def grounded_self_reply(visit: Visit, entry: Entry, evidence: str, pack) -> bool:
    """Self stands only on a reply of hers that says so: the name or a self word ("Rahul", "खुद"), a name given in reply
    to "what is the name?" ("The patient's name is Rahul"), or a correction of that name ("Sorry, I meant Rohit")."""
    name = normalize(str(entry.person_name.value or ""), pack)
    for utterance in visit.transcript[1:]:
        if normalize(utterance, pack) != normalize(evidence, pack):
            continue
        if self_answer(visit, entry, utterance, pack):
            return True
        reply = parse_name_reply(visit, entry, utterance, pack, [])
        if reply and reply[1] is None and normalize(reply[0], pack) == name:
            return True
        corrected = _correction(visit, utterance, pack, any_old=True)
        if corrected and normalize(corrected[1], pack) == name and any(e.id == entry.id for e, _ in corrected[0]):
            return True
    return False
