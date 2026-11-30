"""Bengali runs on the same engine — only languages/bn and demo/scenarios/bn.json differ."""
from datetime import datetime, timezone

import pytest

from app.engine.patch import apply_patch
from app.engine.planner import plan_next
from app.engine.rules import extract_rules
from app.engine.turn import interpret_turn_rules
from app.engine.validate import missing_or_uncertain, validate_visit
from app.lang.yesno import classify_short

NOW = datetime(2026, 11, 27, tzinfo=timezone.utc)


@pytest.mark.parametrize("text,expected", [
    ("হ্যাঁ", "yes"), ("হ্যাঁ, ঠিক আছে।", "yes"), ("না", "no"), ("জানি না", "dont_know"), ("জানি না।", "dont_know"),
    ("ঠিক আছে না?", "unclear"), ("হ্যাঁ, কিন্তু বয়স আট বছর", "other"), ("হুম…", "unclear"),
])
def test_bn_yes_no(bn, text, expected):
    assert classify_short(text, bn) == expected


@pytest.fixture
def visit(bn):
    return validate_visit(extract_rules(bn.scenario.step("visit_main").transcript, bn, worker_id="demo-asha-3"), bn)


def test_bn_main_scenario(visit):
    assert visit.village.value == "সোনারপুর"
    assert visit.households_visited.value == 12
    sick, due = visit.entries
    assert sick.type == "sick_referral" and due.type == "vaccine_due"
    assert sick.person_name.value == "রহিম ভাই" and sick.person_name.status == "confirmed"
    assert sick.relation.value == "daughter"
    assert sick.symptoms.value == "জ্বর" and sick.duration_days.value == 3 and sick.referred_to.value == "PHC"
    assert due.vaccine.value == "measles" and due.count.value == 1
    assert missing_or_uncertain(visit) == [f"entries/{sick.id}/age_years"]


@pytest.mark.parametrize("report, name", [
    ("রিনা সেনের মেয়ের কাশি আছে।", "রিনা সেন"),
    ("আজ রিনার মেয়ের কাশি আছে।", "রিনা"),
])
def test_bn_rules_keep_the_contact_name(bn, report, name):
    contact = validate_visit(extract_rules(report, bn), bn).entries[0].person_name
    assert (contact.value, contact.status) == (name, "confirmed")


def test_bn_question_and_readback(visit, bn):
    q = plan_next(visit, bn, None, None)
    assert q.text == "রহিম ভাই-এর মেয়ের বয়স কত?"
    r = interpret_turn_rules(visit, "সাত বছর।", {"kind": "answer", "path": q.path, "attempt": 0}, bn)
    v = apply_patch(visit, r.ops, "clarified", NOW)
    v.transcript.append("সাত বছর।")
    v = validate_visit(v, bn)
    rb = plan_next(v, bn, {"kind": "answer", "path": q.path, "attempt": 0}, "answer")
    assert rb.kind == "readback"
    assert rb.text == ("আপনি সোনারপুর-এ 12টা বাড়ি গিয়েছেন। আপনি জানিয়েছেন যে রহিম ভাই-এর মেয়ের 3 দিন ধরে জ্বর এবং PHC-তে পাঠানো হয়েছে। "
                       "বয়স 7 বছর। 1টা বাচ্চার measles-এর টিকা বাকি। সব ঠিক আছে?")


def test_bn_corrections(visit, bn):
    r = interpret_turn_rules(visit, "না, বাড়ি তেরোটা ছিল।", {"kind": "confirm", "attempt": 0}, bn)
    assert r.intent == "correct" and [(o.path, o.value) for o in r.ops] == [("households_visited", 13)]
    r = interpret_turn_rules(visit, "হ্যাঁ, কিন্তু বয়স আট বছর।", {"kind": "confirm", "attempt": 0}, bn)
    assert r.intent == "correct" and r.ops[0].value == 8
    assert interpret_turn_rules(visit, "হ্যাঁ, ঠিক আছে।", {"kind": "confirm", "attempt": 0}, bn).intent == "confirm"
