import pytest

from app.engine.rules import extract_rules
from app.engine.turn import interpret_turn_rules


@pytest.fixture
def visit(hi):
    return extract_rules(hi.scenario.step("visit_main").transcript, hi, worker_id="w")


def age_path(visit):
    return f"entries/{visit.entries[0].id}/age_years"


def test_answer_number(visit, hi):
    r = interpret_turn_rules(visit, "सात साल।", {"kind": "answer", "path": age_path(visit), "attempt": 0}, hi)
    assert r.intent == "answer"
    assert [(o.op, o.path, o.value, o.evidence) for o in r.ops] == [("set", age_path(visit), 7, "सात साल।")]


def test_answer_dont_know(visit, hi):
    r = interpret_turn_rules(visit, "पता नहीं।", {"kind": "answer", "path": age_path(visit), "attempt": 0}, hi)
    assert r.intent == "dont_know"
    assert [(o.path, o.value) for o in r.ops] == [(age_path(visit), None)]


def test_answer_unclear(visit, hi):
    r = interpret_turn_rules(visit, "हम्म…", {"kind": "answer", "path": age_path(visit), "attempt": 0}, hi)
    assert r.intent == "unclear" and r.ops == []


def test_answer_text_field_uses_choices(visit, hi):
    path = f"entries/{visit.entries[0].id}/referred_to"
    r = interpret_turn_rules(visit, "सी एच सी भेजा", {"kind": "answer", "path": path, "attempt": 0}, hi)
    assert r.intent == "answer" and r.ops[0].value == "CHC"


def test_confirm_correction_households(visit, hi):
    r = interpret_turn_rules(visit, "नहीं, घर तेरह थे।", {"kind": "confirm", "attempt": 0}, hi)
    assert r.intent == "correct"
    assert [(o.path, o.value) for o in r.ops] == [("households_visited", 13)]


def test_yes_but_is_correction(visit, hi):
    r = interpret_turn_rules(visit, "हाँ, लेकिन उम्र आठ साल है।", {"kind": "confirm", "attempt": 0}, hi)
    assert r.intent == "correct"
    assert [(o.path, o.value) for o in r.ops] == [(age_path(visit), 8)]


def test_plain_confirm_and_deny(visit, hi):
    assert interpret_turn_rules(visit, "हाँ, सही है।", {"kind": "confirm", "attempt": 0}, hi).intent == "confirm"
    assert interpret_turn_rules(visit, "नहीं", {"kind": "confirm", "attempt": 0}, hi).intent == "deny"
    assert interpret_turn_rules(visit, "हम्म…", {"kind": "confirm", "attempt": 0}, hi).intent == "unclear"


def test_correction_mode(visit, hi):
    r = interpret_turn_rules(visit, "घर तेरह थे", {"kind": "correction"}, hi)
    assert r.intent == "correct" and r.ops[0].value == 13
    assert interpret_turn_rules(visit, "कुछ और", {"kind": "correction"}, hi).intent == "unclear"


def test_single_word_answers(visit, hi):
    r = interpret_turn_rules(visit, "सात", {"kind": "answer", "path": age_path(visit), "attempt": 0}, hi)
    assert r.intent == "answer" and r.ops[0].value == 7
    name_path = f"entries/{visit.entries[0].id}/person_name"
    r = interpret_turn_rules(visit, "रमेश", {"kind": "answer", "path": name_path, "attempt": 0}, hi)
    assert r.intent == "answer" and r.ops[0].value == "रमेश"


@pytest.mark.parametrize("utterance,expected", [("पांच साल, नहीं, छह साल", 6), ("5, नहीं, 6", 6)])
def test_answer_self_correction_latest_wins(visit, hi, utterance, expected):
    r = interpret_turn_rules(visit, utterance, {"kind": "answer", "path": age_path(visit), "attempt": 0}, hi)
    assert r.ops[0].value == expected


def test_correction_self_correction_latest_wins(visit, hi):
    r = interpret_turn_rules(visit, "हाँ लेकिन उम्र पांच नहीं छह", {"kind": "confirm", "attempt": 0}, hi)
    assert r.ops[0].value == 6
    r = interpret_turn_rules(visit, "घर दस, नहीं, ग्यारह", {"kind": "correction"}, hi)
    assert r.ops[0].value == 11
