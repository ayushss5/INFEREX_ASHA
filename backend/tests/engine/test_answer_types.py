"""Rule-based fallback (Gemma unavailable): a reply only answers a question if it fits the field asked about.

Seen in the integration test: "सात साल" (seven years) became the village "7 साल", and 7 households.
"""
import pytest

from app.engine.rules import extract_rules
from app.engine.turn import interpret_turn_rules
from app.engine.validate import validate_visit
from app.lang.packs import load_pack
from app.schemas import Visit


def ask(lang, field, reply):
    pack = load_pack(lang)
    if field in ("village", "households_visited"):
        visit, path = Visit(worker_id="w", language=lang), field
    else:
        visit = validate_visit(extract_rules(pack.scenario.step("visit_main").transcript, pack), pack)
        path = f"entries/{visit.entries[0].id}/{field}"
    result = interpret_turn_rules(visit, reply, {"kind": "answer", "path": path, "attempt": 0}, pack)
    return result.intent, (result.ops[0].value if result.ops else None)


@pytest.mark.parametrize("lang, field, reply", [
    ("hi", "village", "सात साल"), ("hi", "village", "7 साल"), ("hi", "households_visited", "सात साल"),
    ("hi", "households_visited", "दस बारह"), ("hi", "households_visited", "सात गोलियाँ लीं"),
    ("hi", "age_years", "तेरह घर"), ("hi", "referred_to", "सात साल"),
    ("hi", "symptoms", "सात साल"), ("hi", "person_name", "सात साल"),
    ("bn", "village", "সাত বছর"), ("bn", "households_visited", "সাত বছর"), ("bn", "age_years", "তেরোটা বাড়ি"),
    ("bn", "referred_to", "সাত বছর"), ("bn", "symptoms", "সাত বছর"), ("bn", "person_name", "সাত বছর"),
])
def test_a_reply_that_does_not_fit_the_question_stays_unresolved(lang, field, reply):
    assert ask(lang, field, reply) == ("unclear", None)


@pytest.mark.parametrize("lang, field, reply, value", [
    ("hi", "village", "रामपुर", "रामपुर"), ("hi", "households_visited", "तेरह", 13), ("hi", "households_visited", "तेरह घर", 13),
    ("hi", "age_years", "सात साल", 7), ("hi", "age_years", "सात", 7), ("hi", "referred_to", "पी एच सी", "PHC"),
    ("hi", "referred_to", "जिला अस्पताल", "जिला अस्पताल"), ("hi", "symptoms", "बुखार", "बुखार"), ("hi", "person_name", "सीता", "सीता"),
    ("bn", "village", "সোনারপুর", "সোনারপুর"), ("bn", "households_visited", "তেরোটা বাড়ি", 13), ("bn", "age_years", "সাত বছর", 7),
    ("bn", "referred_to", "পি এইচ সি", "PHC"), ("bn", "symptoms", "জ্বর", "জ্বর"), ("bn", "person_name", "রিনা", "রিনা"),
])
def test_a_reply_that_fits_is_the_answer(lang, field, reply, value):
    assert ask(lang, field, reply) == ("answer", value)


@pytest.mark.parametrize("lang, reply", [("hi", "हम्म"), ("hi", "पता नहीं क्या कहूँ"), ("bn", "হুম"), ("bn", "কাল বৃষ্টি হয়েছিল")])
def test_ambiguous_replies_to_a_number_question_are_unclear(lang, reply):
    assert ask(lang, "households_visited", reply) == ("unclear", None)


def test_ambiguous_correction_does_not_use_the_word_after_the_field_as_its_value():
    pack = load_pack("bn")
    visit = Visit(worker_id="w", language="bn")
    result = interpret_turn_rules(visit, "নাথ গ্রামের নাম সোনা রহুর", {"kind": "confirm"}, pack)
    assert result.intent == "unclear" and result.ops == []
