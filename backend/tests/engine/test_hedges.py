"""A value she sounded unsure about ("शायद सात साल", "মনে হয় সাত বছর") is never confirmed, whatever the model's confidence."""
from datetime import datetime, timezone

import pytest

from app.engine.patch import apply_patch
from app.engine.rules import extract_rules
from app.engine.validate import validate_visit
from app.schemas import Field, Visit, PatchOp

NOW = datetime(2026, 11, 28, tzinfo=timezone.utc)


def answered_age(pack, reply, evidence=None, source="clarified"):
    """The scripted visit, then her reply to the age question applied as Gemma would (value 7, quoted evidence)."""
    v = validate_visit(extract_rules(pack.scenario.step("visit_main").transcript, pack), pack)
    path = f"entries/{v.entries[0].id}/age_years"
    v = apply_patch(v, [PatchOp(op="set", path=path, value=7, evidence=evidence or reply)], source, NOW)
    v.transcript.append(reply)
    return validate_visit(v, pack).entries[0].age_years


@pytest.mark.parametrize("reply", [
    "शायद सात साल", "लगभग सात साल", "मुझे लगता है सात साल", "सात साल, शायद",
    "मुझे ठीक से याद नहीं, लेकिन उसकी उम्र सात साल होगी",
])
def test_hindi_hedged_age_is_not_confirmed(hi, reply):
    assert answered_age(hi, reply).status == "needs_check"


@pytest.mark.parametrize("reply", ["মনে হয় সাত বছর", "সম্ভবত সাত বছর", "সাত বছর হবে মনে হয়", "ঠিক মনে নেই, তবে সাত বছর হবে"])
def test_bengali_hedged_age_is_not_confirmed(bn, reply):
    assert answered_age(bn, reply).status == "needs_check"


def test_the_hedge_counts_even_when_the_model_quotes_only_the_number(hi, bn):
    assert answered_age(hi, "शायद सात साल", evidence="सात साल").status == "needs_check"
    assert answered_age(bn, "মনে হয় সাত বছর", evidence="সাত বছর").status == "needs_check"


def test_a_hedged_correction_is_not_confirmed(hi):
    assert answered_age(hi, "नहीं, उम्र शायद सात साल है", evidence="सात साल", source="corrected").status == "needs_check"


def test_clear_answers_are_confirmed(hi, bn):
    assert answered_age(hi, "सात साल").status == "confirmed"
    assert answered_age(bn, "সাত বছর").status == "confirmed"


def test_only_whole_words_count_as_hedges(hi, bn):
    # "लगातार" (continuously) is not "लगता है"; "হয়েছে" (has become) is not "মনে হয়"
    assert answered_age(hi, "सात साल, लगातार बीमार है", evidence="सात साल").status == "confirmed"
    assert answered_age(bn, "বয়স সাত বছর হয়েছে", evidence="সাত বছর").status == "confirmed"


def test_a_hedge_in_the_report_flags_the_value_it_qualifies_not_the_whole_sentence(hi):
    said = "आज रामपुर में शायद बारह घर गई।"
    v = Visit(worker_id="demo-asha-1", language="hi", transcript=[said],
              village=Field(value="रामपुर", evidence="रामपुर", confidence=0.95, source="extracted"),
              households_visited=Field(value=12, evidence="बारह घर", confidence=0.95, source="extracted"))
    v = validate_visit(v, hi)
    assert v.households_visited.status == "needs_check"
    assert v.village.status == "confirmed"


def test_a_value_picked_on_screen_is_explicit_and_never_hedged(hi):
    assert answered_age(hi, "शायद सात साल", source="picker").status == "confirmed"


@pytest.mark.parametrize("reply", ["about seven years", "around 7", "roughly seven", "I think seven years", "maybe seven"])
def test_english_hedged_age_is_not_confirmed(en, reply):
    assert answered_age(en, reply).status == "needs_check"


@pytest.mark.parametrize("reply", ["I asked around, she is seven years old", "we talked about her fever, she is seven years old",
                                   "seven years, she was playing around"])
def test_ordinary_about_and_around_are_not_hedges(en, reply):
    assert answered_age(en, reply, evidence="seven years").status == "confirmed"


@pytest.mark.parametrize("lang, reply", [("hi", "करीब सात साल"), ("bn", "প্রায় সাত বছর")])
def test_approximately_before_a_number_is_a_hedge(lang, reply, hi, bn):
    assert answered_age({"hi": hi, "bn": bn}[lang], reply).status == "needs_check"


def test_near_a_place_is_not_a_hedge(hi):
    # "करीब" also means "near": "PHC के करीब रहती है" (lives near the PHC) says nothing about the age
    assert answered_age(hi, "PHC के करीब रहती है, उम्र सात साल", evidence="सात साल").status == "confirmed"


def test_about_before_the_count_in_the_report_flags_only_that_count(en):
    said = "Today I walked around Rampur and visited about twelve houses."
    v = Visit(worker_id="demo-asha-1", language="en", transcript=[said],
              village=Field(value="Rampur", evidence="Rampur", confidence=0.95, source="extracted"),
              households_visited=Field(value=12, evidence="twelve houses", confidence=0.95, source="extracted"))
    v = validate_visit(v, en)
    assert v.households_visited.status == "needs_check"
    assert v.village.status == "confirmed"


# "I don't remember EXACTLY" after giving a number is uncertainty, not "I don't know": real Gemma (28 Nov) marked the
# hedged count as unknown, quoting "ঠিক মনে নেই", and the count was never asked although she had said "বারোটা".
from app.engine.validate import missing_or_uncertain  # noqa: E402


def _counted(pack, said, quote):
    v = Visit(worker_id="w", language=pack.code, transcript=[said],
              village=Field(value="x", source="picker"),
              households_visited=Field(value=None, evidence=quote, source="said_unknown"))
    return validate_visit(v, pack)


@pytest.mark.parametrize("lang, said, quote", [
    ("bn", "আজ সোনারপুরে মনে হয় বারোটা বাড়ি গেলাম, ঠিক মনে নেই।", "ঠিক মনে নেই"),
    ("hi", "आज रामपुर में शायद बारह घर गई, ठीक से याद नहीं।", "ठीक से याद नहीं"),
])
def test_a_qualified_hedge_is_not_a_declared_unknown(lang, said, quote, hi, bn):
    v = _counted({"hi": hi, "bn": bn}[lang], said, quote)
    assert v.households_visited.source != "said_unknown"
    assert "households_visited" in missing_or_uncertain(v)          # asked, not dropped


@pytest.mark.parametrize("lang, said, quote", [("hi", "घर कितने थे पता नहीं।", "पता नहीं"), ("en", "I'm not sure how many houses.", "not sure")])
def test_a_plain_dont_know_is_still_a_declared_unknown(lang, said, quote, hi, en):
    v = _counted({"hi": hi, "en": en}[lang], said, quote)
    assert v.households_visited.source == "said_unknown"
    assert "households_visited" not in missing_or_uncertain(v)
