from app.engine.validate import is_complete, missing_or_uncertain, validate_visit
from app.schemas import Entry, Field, Visit

TRANSCRIPT = "आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।"


def f(value, evidence=None, confidence=0.9, source="extracted"):
    return Field(value=value, evidence=evidence, confidence=confidence, source=source)


def sick(**kw):
    # the extraction of TRANSCRIPT, which says how long ("तीन दिन से"): duration is required for an illness
    base = dict(type="sick_referral", person_name=f("रमेश जी", "रमेश जी के बेटे"), relation=f("son", "बेटे"),
                symptoms=f("बुखार", "बुखार है"), duration_days=f(3, "तीन दिन से"), referred_to=f("PHC", "पी एच सी भेजा"))
    base.update(kw)
    return Entry(**base)


def visit(entries=(), **kw):
    base = dict(worker_id="w", language="hi", transcript=[TRANSCRIPT], village=f("रामपुर", "रामपुर में"),
                households_visited=f(12, "बारह घर"), entries=list(entries))
    base.update(kw)
    return Visit(**base)


def test_invented_name_rejected(hi):
    v = validate_visit(visit([sick(person_name=f("सुरेश", "सुरेश"))]), hi)
    assert v.entries[0].person_name.value is None
    assert v.entries[0].person_name.status == "missing"


def test_low_confidence_needs_check(hi):
    assert validate_visit(visit(village=f("रामपुर", "रामपुर में", 0.69)), hi).village.status == "needs_check"
    assert validate_visit(visit(village=f("रामपुर", "रामपुर में", 0.7)), hi).village.status == "confirmed"


def test_evidence_must_match(hi):
    v = validate_visit(visit(households_visited=f(15, "पंद्रह घर")), hi)
    assert v.households_visited.status == "needs_check"


def test_missing_required_listed(hi):
    e = sick()
    v = validate_visit(visit([e]), hi)
    assert missing_or_uncertain(v) == [f"entries/{e.id}/age_years"]
    assert not is_complete(v)


def test_zero_households_with_entries_contradiction(hi):
    v = validate_visit(visit([sick()], households_visited=f(0, "रामपुर में")), hi)
    assert v.households_visited.status == "needs_check"


def test_clarified_value_confirmed(hi):
    v = visit([sick(age_years=f(7, "सात साल", None, "clarified"))], transcript=[TRANSCRIPT, "सात साल।"])
    v = validate_visit(v, hi)
    assert v.entries[0].age_years.status == "confirmed"
    assert missing_or_uncertain(v) == []
    assert is_complete(v)


def test_out_of_range_needs_check(hi):
    v = visit([sick(age_years=f(300, "सात साल", None, "clarified"))], transcript=[TRANSCRIPT, "सात साल।"])
    assert validate_visit(v, hi).entries[0].age_years.status == "needs_check"


def test_numeric_string_coerced(hi):
    v = validate_visit(visit(households_visited=f("12", "बारह घर")), hi)
    assert v.households_visited.value == 12


def test_declared_unknown_not_asked_but_incomplete(hi):
    e = sick(age_years=Field(value=None, source="picker", status="missing"))
    v = validate_visit(visit([e]), hi)
    assert missing_or_uncertain(v) == []
    assert not is_complete(v)


def test_duplicate_entry_flagged(hi):
    v = validate_visit(visit([sick(), sick()]), hi)
    assert v.entries[1].person_name.status == "needs_check"


def test_village_value_must_match_its_evidence(hi):
    assert validate_visit(visit(village=f("सीतापुर", "रामपुर में")), hi).village.status == "needs_check"


def test_invented_diagnosis_not_confirmed(hi):
    v = validate_visit(visit([sick(symptoms=f("टीबी", "बुखार है"))]), hi)
    assert v.entries[0].symptoms.status == "needs_check"


def test_facility_must_match_evidence(hi):
    assert validate_visit(visit([sick(referred_to=f("CHC", "पी एच सी भेजा"))]), hi).entries[0].referred_to.status == "needs_check"
    assert validate_visit(visit([sick(referred_to=f("PHC", "पी एच सी भेजा"))]), hi).entries[0].referred_to.status == "confirmed"


def test_number_must_be_said_in_evidence(hi):
    v = visit([sick(age_years=f(7, TRANSCRIPT, None, "clarified"))])
    assert validate_visit(v, hi).entries[0].age_years.status == "needs_check"


def test_relation_canonical_matches_surface_form(hi):
    assert validate_visit(visit([sick(relation=f("son", "बेटे"))]), hi).entries[0].relation.status == "confirmed"
    assert validate_visit(visit([sick(relation=f("daughter", "बेटे"))]), hi).entries[0].relation.status == "needs_check"


def test_two_different_numbers_in_the_evidence_are_ambiguous(hi):
    v = visit(households_visited=f(10, "दस-बारह घर"), transcript=["आज रामपुर में दस-बारह घर गई।"])
    assert validate_visit(v, hi).households_visited.status == "needs_check"
    age = sick(age_years=f(7, "शायद सात या आठ साल", None, "clarified"))
    v = validate_visit(visit([age], transcript=[TRANSCRIPT, "शायद सात या आठ साल"]), hi)
    assert v.entries[0].age_years.status == "needs_check"


def test_a_self_correction_is_not_ambiguous(hi):
    v = visit(households_visited=f(11, "दस घर, नहीं, ग्यारह घर"), transcript=["आज रामपुर में दस घर, नहीं, ग्यारह घर गई।"])
    assert validate_visit(v, hi).households_visited.status == "confirmed"


def test_worker_saying_she_does_not_know_is_kept_as_unknown(hi):
    said = TRANSCRIPT + " बेटे की उम्र मुझे नहीं पता।"
    e = sick(age_years=Field(value=None, evidence="उम्र मुझे नहीं पता", source="said_unknown"))
    v = validate_visit(visit([e], transcript=[said]), hi)
    assert v.entries[0].age_years.status == "missing" and v.entries[0].age_years.source == "said_unknown"
    assert missing_or_uncertain(v) == [] and not is_complete(v)


def test_unknown_claim_without_a_dont_know_phrase_is_still_asked(hi):
    e = sick(age_years=Field(value=None, evidence="बुखार है", source="said_unknown"))
    v = validate_visit(visit([e]), hi)
    assert v.entries[0].age_years.source == "extracted"
    assert missing_or_uncertain(v) == [f"entries/{e.id}/age_years"]
