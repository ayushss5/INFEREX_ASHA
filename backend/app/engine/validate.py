"""Server-side checks that decide every field's status. Model confidence is never the only gate.

A field is `confirmed` only when it has a value, its evidence is found in what the worker actually said,
it is in range and nothing contradicts it. Names that never appear in the transcript are removed.
"""

import re

from app.engine.answers import duration_in, duration_parts, duration_value, referral_status
from app.engine.identity import (NEGATIONS, explicit_patient_evidence, grounded_self_reply, named_as_relative,
                                 named_subject_evidence, relation_codes, relation_words)
from app.engine.illness import ILLNESS_FIELD, needs_illness_answer, validate_illness
from app.engine.rules import apply_self_corrections
from app.lang.normalize import contains, normalize, occurrences, parse_int
from app.lang.yesno import classify_short
from app.knowledge import CHOICE_FIELDS, PROGRAM_FOR_TYPE, required_for
from app.schemas import ENTRY_FIELDS, NO_REFERRAL, NUMERIC_FIELDS, RANGES, RELATIONS, REQUIRED, SELF, Entry, Field, Visit

HEDGE_WINDOW = 3  # in the visit report, words just before a value that can qualify it: "…में शायद बारह घर"
GENERIC_PERSON_NAMES = {"patient", "the patient", "a patient", "unknown patient", "someone"}
CLAUSE_BREAK = re.compile(r"[,.!?;।]|\b(?:but|instead|लेकिन|परंतु|কিন্তু)\b", re.IGNORECASE)
ALTERNATIVES = {"or", "या", "অথবা", "বা"}
AGE_OTHER_UNITS = {
    "day", "days", "week", "weeks", "month", "months",
    "दिन", "हफ्ते", "सप्ताह", "महीना", "महीने", "माह", "मास",
    "দিন", "সপ্তাহ", "মাস", "মাসের",
}
SIGNED_NUMBER = re.compile(r"(?<!\w)[−–-]\s*(\d+)")


def _declared_unknown(field: Field) -> bool:
    """The worker said she does not know (in her description, or with the "don't know" choice). Kept as unknown."""
    return field.value is None and field.source in ("picker", "said_unknown")


def _qualified_hedges(pack) -> list[str]:
    """Hedges that add to a "don't know" phrase ("ঠিক মনে নেই" = don't remember EXACTLY, around "মনে নেই"): she is
    unsure of a value she may have given, which is not the same as not knowing it."""
    return [h for h in pack.lexicon.hedges
            if any(contains(h, d, pack) and normalize(h, pack) != normalize(d, pack) for d in pack.lexicon.dont_know)]


def _unknown_is_said(field: Field, said: str, pack) -> bool:
    """A model may only mark a value as unknown if the quoted words are hers and contain a "don't know" phrase,
    and are not a qualified hedge (then the value is asked about instead of dropped)."""
    ev = field.evidence or ""
    return (bool(ev) and contains(said, ev, pack) and any(contains(ev, p, pack) for p in pack.lexicon.dont_know)
            and not any(contains(ev, h, pack) for h in _qualified_hedges(pack)))


# relation_codes (the relations a text names) lives in engine/identity.py; it is imported above for older callers.


def _bare_relation(text: str, pack) -> str | None:
    """A word that is a relation only as a whole answer ("भाई", "বোন"): in a longer phrase it can be an honorific."""
    words = {normalize(word, pack): code for word, code in pack.lexicon.bare_relations.items()}
    return words.get(normalize(text, pack))


def _relation_code(value, pack) -> str | None:
    """A relation code, or one of the pack's words for one. Anything else ("nephew") is not a relation the app
    records: None, so it stays unresolved and is asked about; it is never swapped for a different relation."""
    if value in RELATIONS or value == SELF:
        return value
    if code := _bare_relation(str(value), pack):
        return code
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


def choice_words(name: str, code: str, pack) -> list[str]:
    """Words that mean this answer of a fixed-answer field in the pack's language (yes/no fields also take the
    pack's yes/no words)."""
    words = list(pack.lexicon.choice_words.get(name, {}).get(code, [])) + [code]
    if set(CHOICE_FIELDS.get(name, ())) == {"yes", "no"}:
        words += pack.lexicon.yes if code == "yes" else pack.lexicon.no
    return words


def choice_code(name: str, value, pack) -> str | None:
    """The answer code for a value: the code itself, or exactly one code whose words it contains."""
    if value in CHOICE_FIELDS[name]:
        return value
    codes = {code for code in CHOICE_FIELDS[name] if any(contains(str(value), w, pack) for w in choice_words(name, code, pack))}
    return codes.pop() if len(codes) == 1 else None


def _coerce_numeric(field: Field, pack) -> None:
    if isinstance(field.value, str):
        field.value = parse_int(field.value, pack)


def _completed_quote(evidence: str, utterances: list[str], pack) -> tuple[str, object] | None:
    """A quote clipped to its number ("Seven" from "Seven months", "4" from "4 दिन से"), completed with the words she
    said right after it, when they make one duration. Her words, not the model's: the number alone has no unit."""
    quoted = normalize(evidence, pack).split()
    if not quoted or not quoted[-1].isdigit():
        return None
    for text in reversed(utterances):
        tokens = normalize(text, pack).split()
        for at in occurrences(tokens, quoted, pack):
            for extra in range(1, 4):
                words = " ".join(tokens[at:at + len(quoted) + extra])
                if (value := duration_in(words, pack)) is not None:
                    return words, value
    return None


def _canonical_duration(field: Field, utterances: list[str], pack) -> None:
    """The illness duration as she said it (engine/answers.py): an int of days only for days and weeks, otherwise a
    canonical string ("2 months"). A model's day count for hours, months or years ("two months" → 60, or "5 মাস"
    read as 5) is replaced by the duration her quoted words state; it is never a converted number of days."""
    if isinstance(field.value, str):
        parts = duration_parts(field.value)
        field.value = duration_value(parts) if parts is not None else duration_in(field.value, pack) or parse_int(field.value, pack)
    if field.source == "picker" or not field.evidence:
        return
    stated = duration_in(field.evidence, pack)
    if stated is None and (completed := _completed_quote(field.evidence, utterances, pack)):
        field.evidence, stated = completed
    if stated is not None and not isinstance(stated, int):
        field.value = stated


def _value_supported(name: str, field: Field, pack) -> bool:
    """The value itself must be what the evidence says, not merely accompanied by some quote."""
    evidence = field.evidence or ""
    if name == "referred_to" and field.value == NO_REFERRAL:
        return (field.source == "clarified" and classify_short(evidence, pack) == "no"
                or normalize(evidence, pack) == normalize(pack.prompts["referral.none"], pack)
                or referral_status(evidence, pack) == "no")   # "not referred", "रेफ़र नहीं किया", "রেফার করিনি"
    if name == "referred_to" and referral_status(evidence, pack) == "no":
        return False
    if name == "referred":   # her words say she did ("Yes", "I referred him", "PHC") or did not ("No, I did not refer")
        return referral_status(evidence, pack) == field.value
    if name == "duration_days":   # "since yesterday" is 1 day, "2 weeks" is 14 (not 2), "two months" is "2 months"
        stated = duration_in(evidence, pack)
        return stated is not None and stated == field.value   # a number without its unit ("five") is not a duration
    if name in NUMERIC_FIELDS:
        # after self-corrections, the quote must contain exactly this one number: "दस-बारह घर" (10-12) is ambiguous
        numbers = {t for t in apply_self_corrections(normalize(evidence, pack), pack).split() if t.isdigit()}
        return numbers == {str(field.value)}
    if name == "relation":
        forms = [k for k, v in relation_words(pack).items() if v == field.value] + [str(field.value)]
        return any(contains(evidence, form, pack) for form in forms) or _bare_relation(evidence, pack) == field.value
    if name in CHOICE_FIELDS:   # her words say this answer, and not another one
        says = {code for code in CHOICE_FIELDS[name] if any(contains(evidence, w, pack) for w in choice_words(name, code, pack))}
        return says == {field.value}
    return contains(evidence, str(field.value), pack)


# Counts (houses, children, programme numbers) given in a reply are checked like ages: real Gemma 4 confirmed 9 houses
# from "घर नौ नहीं थे" (not nine) and from "आठ या नौ घर" (eight or nine) by quoting only the "nine". Report values keep
# their existing checks.
COUNT_FIELDS = NUMERIC_FIELDS - {"age_years", "duration_days"}


def _contradicted(name: str, field: Field, utterances: list[str], pack) -> bool:
    """Check the actual reply so a model cannot clip a positive quote out of a negation."""
    checked = {"relation", "symptoms", "age_years", "duration_days"} | (
        COUNT_FIELDS if field.source in ("clarified", "corrected") else set())
    if name not in checked or field.source == "picker" or not field.evidence:
        return False
    evidence = normalize(field.evidence, pack).split()
    if not evidence:
        return False
    forms = [str(field.value)]
    as_said = name == "duration_days" and not isinstance(field.value, int)   # "2 months" is "दो महीने" in her words
    if as_said:
        forms = [field.evidence]
    if name == "relation":
        forms += [word for word, code in relation_words(pack).items() if code == field.value]
    phrases = _phrases(forms, pack)
    relevant = [text for text in utterances if contains(text, field.evidence, pack)]
    if not relevant:
        return False
    text = relevant[-1] if field.source in ("clarified", "corrected") else relevant[0]
    if name == "age_years" and (
        (field.source in ("clarified", "corrected") and text.rstrip().endswith("?"))
        or any(normalize(match[1], pack) == str(field.value) for match in SIGNED_NUMBER.finditer(text))
    ):
        return True
    other_units = set(normalize(" ".join(pack.lexicon.duration_other_units), pack).split())
    reply_no = {normalize(w, pack) for w in pack.lexicon.no}
    negative, positive = False, False
    for n, clause in enumerate(CLAUSE_BREAK.split(text)):
        tokens = normalize(clause, pack).split()
        if not occurrences(tokens, evidence, pack) and not contains(field.evidence, clause, pack):
            continue
        if name == "relation" and ALTERNATIVES.intersection(tokens) and len(relation_codes(clause, pack)) > 1:
            return True
        for phrase in phrases:
            for i in occurrences(tokens, phrase, pack):
                start = max(0, i - 3)
                before = tokens[start:i]
                after = tokens[i + len(phrase):i + len(phrase) + 2]
                if name in COUNT_FIELDS or name == "duration_days":
                    # "नहीं घर नौ थे": a reply that starts with "no" answers the read-back; in "आठ नहीं नौ" the "नहीं"
                    # is the eight's. Neither negates this number (speech recognition gives no commas to split on).
                    before = [t for j, t in enumerate(before, start) if not (t in NEGATIONS and (
                        (n == 0 and j == 0 and t in reply_no) or (j > 0 and tokens[j - 1].isdigit())))]
                suffix_negated = pack.code in ("hi", "bn") and bool(NEGATIONS.intersection(after))
                # "7 months" is not an age in years, and "Seven months" or "2 hours" not a number of days, even when a
                # model quotes only the number
                wrong_unit = bool(after) and (name == "age_years" and after[0] in AGE_OTHER_UNITS
                                              or name == "duration_days" and not as_said and after[0] in other_units)
                # two numbers for one value: "7 or 8 years", "2 or 3 days", "आठ या नौ घर", "आठ नौ घर"
                alternate_number = name in {"age_years", "duration_days"} | COUNT_FIELDS and (
                    (len(before) >= 2 and before[-1] in ALTERNATIVES and before[-2].isdigit())
                    or (len(after) == 2 and after[0] in ALTERNATIVES and after[1].isdigit())
                ) or name in COUNT_FIELDS and ((i > 0 and tokens[i - 1].isdigit()) or (bool(after) and after[0].isdigit()))
                if NEGATIONS.intersection(before) or suffix_negated or wrong_unit or alternate_number:
                    negative = True
                else:
                    positive = True
    return negative and not positive


def _status(name: str, field: Field, said: str, pack, utterances: list[str]) -> Field:
    field = field.model_copy()
    if name == "duration_days":
        _canonical_duration(field, utterances, pack)
    elif name in NUMERIC_FIELDS:
        _coerce_numeric(field, pack)
    if name in CHOICE_FIELDS and field.value is not None:
        code = choice_code(name, field.value, pack)
        if code is None:
            return Field(evidence=field.evidence, source=field.source, status="missing")
        field.value = code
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
    if name in ("person_name", "patient_name"):   # a name must be one she said, and not "the patient"
        value = str(field.value)
        generic = {"", normalize(pack.prompts["who.unknown"], pack), *GENERIC_PERSON_NAMES}
        if normalize(value, pack) in generic:
            return Field(source="extracted", status="missing")
        if field.source != "picker" and not contains(said, value, pack):
            return Field(source=field.source, status="missing")
    status = "confirmed"
    if field.source != "picker" and (
        not field.evidence or not contains(said, field.evidence, pack) or not _value_supported(name, field, pack)
    ):
        status = "needs_check"
    if field.source == "extracted" and field.confidence is not None and field.confidence < 0.7:
        status = "needs_check"
    if hedged(field, utterances, pack) or _contradicted(name, field, utterances, pack):
        status = "needs_check"
    low, high = RANGES.get(name, (None, None))
    if low is not None and isinstance(field.value, int) and not low <= field.value <= high:
        status = "needs_check"
    field.status = status
    return field


def _entry_key(entry: Entry) -> tuple:
    return (entry.type, entry.vaccine.value, entry.person_name.value, entry.relation.value, entry.patient_name.value)


def _settle_referral(entry: Entry, changed: dict[str, int]) -> None:
    """Whether she referred the patient (referred) and where (referred_to) answer one question, so each follows from
    the other once that one is confirmed: a destination means yes, "No referral" means no, and a no needs no destination.
    When both are confirmed and disagree, the one she changed last wins ("No, I did not refer him" at the read-back);
    if neither was changed after the report, both are asked again. A yes never keeps an unconfirmed "No referral"."""
    referred, place = entry.referred, entry.referred_to
    says = None if place.value is None else ("no" if place.value == NO_REFERRAL else "yes")
    referred_ok, place_ok = referred.status == "confirmed", place.status == "confirmed"
    if referred_ok and place_ok and says and referred.value != says:
        place_at, referred_at = changed.get(f"entries/{entry.id}/referred_to", -1), changed.get(f"entries/{entry.id}/referred", -1)
        if place_at == referred_at:
            referred.status = place.status = "needs_check"
            return
        if referred_at > place_at:   # her newer yes or no stands; the old destination does not
            entry.referred_to = place = Field()
            place_ok = says = None
        else:
            referred_ok = False
    if place_ok and says and (not referred_ok or referred.value == says):
        if not referred_ok:
            entry.referred = Field(value=says, evidence=place.evidence, status="confirmed", source=place.source)
    elif referred_ok and referred.value == "no" and not place_ok:
        entry.referred_to = Field(value=NO_REFERRAL, evidence=referred.evidence, status="confirmed", source=referred.source)
    elif referred_ok and referred.value == "yes" and place.value == NO_REFERRAL:
        entry.referred_to = Field()


def _redundant_home_visit(entry: Entry, linked_patients: set[str], pack) -> bool:
    return (
        entry.type == "home_visit"
        and entry.person_name.status == "confirmed"
        and normalize(str(entry.person_name.value), pack) in linked_patients
        and entry.relation.value in (None, SELF)
        and all(getattr(entry, name).value is None for name in ENTRY_FIELDS if name not in {"person_name", "relation"})
    )


def validate_visit(visit: Visit, pack) -> Visit:
    v = visit.model_copy(deep=True)
    said = " ".join(v.transcript)
    v.village = _status("village", v.village, said, pack, v.transcript)
    v.households_visited = _status("households_visited", v.households_visited, said, pack, v.transcript)
    seen: set[tuple] = set()
    home_visits: set[tuple] = set()
    changed = {item.path: i for i, item in enumerate(v.history)}   # when each field last changed
    linked_patients: set[str] = set()
    entries = []
    for entry in v.entries:
        stated_relation = entry.relation.value
        for name in ENTRY_FIELDS:
            setattr(entry, name, _status(name, getattr(entry, name), said, pack, v.transcript))
        if (entry.type == "sick_referral" and entry.patient_name.status == "confirmed" and entry.person_name.value is None
                and stated_relation in (None, SELF) and not _declared_unknown(entry.person_name)):
            # the only person named is the patient (a model may give that name as patient_name): they are the named
            # person, and whether they are the patient is then decided like any named person's
            entry.person_name, entry.patient_name = entry.patient_name, Field()
        elif (entry.type == "sick_referral" and entry.person_name.status == "confirmed" and entry.patient_name.value is None
                and entry.relation.status == "confirmed" and named_as_relative(v, entry, pack)):
            # "Ramesh ji's son Rahul": Gemma gives Rahul as the named person, which would read "Rahul's son". Rahul is the
            # son; whose son is not recorded, so the read-back says "Rahul (son)"
            entry.patient_name, entry.person_name = entry.person_name, Field()
        relation = entry.relation
        if entry.type == "sick_referral" and stated_relation in (None, SELF) and not _declared_unknown(relation):
            if relation.value == SELF and relation.source in ("clarified", "corrected"):
                relation.status = ("confirmed" if entry.person_name.status == "confirmed" and relation.evidence
                                   and grounded_self_reply(v, entry, relation.evidence, pack) else "needs_check")
            elif relation.source == "extracted" and (evidence := explicit_patient_evidence(v, entry, pack)
                                                     or named_subject_evidence(v, entry, pack)):
                entry.relation = Field(value=SELF, evidence=evidence, status="confirmed")
                name = normalize(str(entry.person_name.value), pack)
                if len(occurrences(normalize(v.transcript[0], pack).split(), name.split(), pack)) == 1:
                    linked_patients.add(name)
        if entry.type == "sick_referral":
            patient = entry.patient_name
            if entry.relation.value == SELF and patient.value is not None:
                if normalize(str(patient.value), pack) == normalize(str(entry.person_name.value or ""), pack):
                    entry.patient_name = Field()   # self: the named person is the patient, so this repeats the name
                else:   # "self" for one person and the patient's own name for another: ask who is unwell
                    patient.status = entry.relation.status = "needs_check"
            _settle_referral(entry, changed)
        if entry.type == "home_visit" and v.confirmed_at is None:
            facts = tuple((name, normalize(str(field.value), pack))
                          for name in ENTRY_FIELDS if (field := getattr(entry, name)).status == "confirmed")
            # A relation by itself does not identify a person or provide a visit detail.
            if not any(name != "relation" for name, _ in facts) or facts in home_visits:
                continue
            home_visits.add(facts)
            entries.append(entry)
            continue
        key = _entry_key(entry)
        if key in seen:
            for name in ENTRY_FIELDS:
                fld = getattr(entry, name)
                if fld.value is not None:
                    fld.status = "needs_check"
        seen.add(key)
        entries.append(entry)
    v.entries = [entry for entry in entries if v.confirmed_at is not None or not _redundant_home_visit(entry, linked_patients, pack)]
    for entry in v.entries:
        # On a programme visit the named person is the beneficiary unless a relation is stated. An unsupported "self"
        # from the model is dropped (never confirmed): left as "check this" it would never be asked (relation is
        # optional here) and would flag every read-back.
        if entry.type in PROGRAM_FOR_TYPE and entry.relation.value == SELF and entry.relation.status != "confirmed":
            entry.relation = Field()
    if v.households_visited.value == 0 and v.entries:
        v.households_visited.status = "needs_check"
    validate_illness(v, pack)
    return v


def required_fields(entry: Entry) -> list[str]:
    """What this entry needs, in asking order. A programme visit's list comes from the knowledge file. A sick person
    identified by their own name and her relation to them ("my mother Sita") needs no other named person; a confirmed
    destination (or "No referral") already says whether she referred them."""
    if entry.type in PROGRAM_FOR_TYPE:
        return required_for(entry)
    fields = list(REQUIRED[entry.type])
    if entry.type == "sick_referral":
        if (entry.patient_name.status == "confirmed" and entry.relation.status == "confirmed"
                and entry.relation.value not in (None, SELF) and entry.person_name.status != "confirmed"):
            fields.remove("person_name")
        if entry.referred_to.status == "confirmed":
            fields.remove("referred")
    return fields


def _required(visit: Visit):
    for name in REQUIRED["visit"]:
        yield name, getattr(visit, name)
    if needs_illness_answer(visit):
        yield ILLNESS_FIELD, visit.illness_reported or Field()
    for entry in visit.entries:
        for name in required_fields(entry):
            yield f"entries/{entry.id}/{name}", getattr(entry, name)


# Questions about these fields name the patient ("{who} की उम्र कितनी है?"). When she has said she does not know who
# is sick, none of them is asked: the record stays incomplete and flagged for the supervisor instead.
IDENTITY_DEPENDENT = ("symptoms", "referred", "referred_to", "age_years", "duration_days")


def missing_or_uncertain(visit: Visit) -> list[str]:
    """Paths still to ask about, in asking order. Fields the worker declared unknown are not re-asked; who the patient
    is to someone cannot be asked when she does not know that person's name; and when she does not know who is sick,
    nothing that names the patient is asked."""
    skip = {f"entries/{e.id}/relation" for e in visit.entries if _declared_unknown(e.person_name)}
    skip |= {f"entries/{e.id}/{f}" for e in visit.entries if e.type == "sick_referral" and _declared_unknown(e.relation)
             for f in IDENTITY_DEPENDENT}
    # she does not know whether she referred them: where is not asked either
    skip |= {f"entries/{e.id}/referred_to" for e in visit.entries if _declared_unknown(e.referred)}
    return [path for path, fld in _required(visit)
            if fld.status != "confirmed" and not _declared_unknown(fld) and path not in skip]


def is_complete(visit: Visit) -> bool:
    return all(fld.status == "confirmed" for _, fld in _required(visit))
