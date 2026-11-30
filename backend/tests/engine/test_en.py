from datetime import datetime, timezone

import pytest

from app.engine.patch import apply_patch
from app.engine.planner import plan_next
from app.engine.rules import extract_rules
from app.engine.turn import interpret_turn_rules
from app.engine.validate import missing_or_uncertain, validate_visit
from app.lang.normalize import normalize, parse_int
from app.lang.yesno import classify_short

NOW = datetime(2026, 11, 27, tzinfo=timezone.utc)


def test_en_numbers(en):
    assert normalize("twenty one houses", en) == "21 houses"
    assert normalize("twenty-one houses", en) == "21 houses"
    assert parse_int("Seven years.", en) == 7


@pytest.mark.parametrize("text,expected", [
    ("Yes", "yes"), ("yeah", "yes"), ("Yes, that's right.", "yes"), ("Yes, that's correct.", "yes"),
    ("Yes, that's correct, but he is 22.", "other"), ("nope", "no"), ("No", "no"),
    ("I don't know.", "dont_know"), ("Yes, but the age is eight.", "other"), ("Hmm…", "unclear"), ("right?", "unclear"),
])
def test_en_yes_no(en, text, expected):
    assert classify_short(text, en) == expected


@pytest.fixture
def visit(en):
    return validate_visit(extract_rules(en.scenario.step("visit_main").transcript, en, worker_id="demo-asha-1"), en)


def test_en_main_scenario_preserves_name_case(visit):
    assert visit.village.value == "Rampur"
    assert visit.households_visited.value == 12
    sick, due = visit.entries
    assert sick.person_name.value == "Ramesh ji" and sick.person_name.status == "confirmed"
    assert sick.relation.value == "son" and sick.symptoms.value == "fever"
    assert sick.duration_days.value == 3 and sick.referred_to.value == "PHC"
    assert due.vaccine.value == "measles" and due.count.value == 1
    assert missing_or_uncertain(visit) == [f"entries/{sick.id}/age_years"]


@pytest.mark.parametrize("report, name", [
    ("Rina Sen’s daughter has a cough.", "Rina Sen"),
    ("Today Rina’s daughter has a cough.", "Rina"),
])
def test_en_rules_keep_the_contact_name(en, report, name):
    contact = validate_visit(extract_rules(report, en), en).entries[0].person_name
    assert (contact.value, contact.status) == (name, "confirmed")


def test_en_dialogue(visit, en):
    q = plan_next(visit, en, None, None)
    assert q.text == "How old is Ramesh ji's son?"
    r = interpret_turn_rules(visit, "Seven years.", {"kind": "answer", "path": q.path, "attempt": 0}, en)
    v = apply_patch(visit, r.ops, "clarified", NOW)
    v.transcript.append("Seven years.")
    v = validate_visit(v, en)
    rb = plan_next(v, en, {"kind": "answer", "path": q.path, "attempt": 0}, "answer")
    assert rb.text == ("You visited 12 houses in Rampur. You reported fever for 3 days for Ramesh ji's son and a referral to PHC. Age 7 years. "
                       "1 child is due for the measles vaccine. Is everything correct?")
    r = interpret_turn_rules(v, "No, it was thirteen houses.", {"kind": "confirm", "attempt": 0}, en)
    assert [(o.path, o.value) for o in r.ops] == [("households_visited", 13)]
    r = interpret_turn_rules(v, "Yes, but the age is eight.", {"kind": "confirm", "attempt": 0}, en)
    assert r.intent == "correct" and r.ops[0].value == 8


def test_en_turn_self_correction(visit, en):
    path = f"entries/{visit.entries[0].id}/age_years"
    assert interpret_turn_rules(visit, "he is 5 no actually 6", {"kind": "answer", "path": path, "attempt": 0}, en).ops[0].value == 6
    assert interpret_turn_rules(visit, "houses 10, no, 11", {"kind": "confirm", "attempt": 0}, en).ops[0].value == 11
