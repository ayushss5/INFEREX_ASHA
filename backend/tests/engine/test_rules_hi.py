from app.engine.rules import apply_self_corrections, extract_rules
from app.engine.validate import missing_or_uncertain, validate_visit


def main_transcript(hi):
    return hi.scenario.step("visit_main").transcript


def test_hindi_main_scenario(hi):
    v = extract_rules(main_transcript(hi), hi, worker_id="w")
    assert v.village.value == "रामपुर"
    assert v.households_visited.value == 12
    assert [e.type for e in v.entries] == ["sick_referral", "vaccine_due"]
    sick, due = v.entries
    assert sick.person_name.value == "रमेश जी"
    assert sick.relation.value == "son"
    assert sick.symptoms.value == "बुखार"
    assert sick.duration_days.value == 3
    assert sick.referred_to.value == "PHC"
    assert sick.age_years.value is None
    assert due.vaccine.value == "measles"
    assert due.count.value == 1  # "दो … नहीं, सिर्फ एक" → latest correction wins
    v = validate_visit(v, hi)
    assert missing_or_uncertain(v) == [f"entries/{sick.id}/age_years"]


def test_self_correction_latest_wins(hi):
    v = extract_rules("दो… नहीं, एक बच्चे का टीका बाकी है", hi, worker_id="w")
    # vaccine name missing here, count must still be 1
    assert apply_self_corrections("2 नहीं 1 बच्चे का टीका बाकी है", hi) == "1 बच्चे का टीका बाकी है"
    assert apply_self_corrections("2 बच्चों का measles का टीका बाकी है नहीं सिर्फ 1 का", hi) == "1 बच्चों का measles का टीका बाकी है"
    assert v.households_visited.value is None


def test_negation_without_number_untouched(hi):
    assert apply_self_corrections("बुखार नहीं है", hi) == "बुखार नहीं है"


def test_no_invention(hi):
    v = extract_rules("आज घर गई", hi, worker_id="w")
    assert v.village.value is None
    assert v.households_visited.value is None
    assert v.entries == []


def test_evidence_and_transcript_recorded(hi):
    v = extract_rules(main_transcript(hi), hi, worker_id="w")
    assert v.transcript == [main_transcript(hi)]
    assert v.village.evidence and v.village.confidence == 0.9
