"""Bengali facility names in the forms speech recognition writes them, glued to the locative "-তে" included."""
import pytest

from app.engine.rules import extract_rules
from app.engine.turn import interpret_turn_rules
from app.engine.validate import validate_visit
from app.lang.normalize import contains
from app.schemas import Entry, Field, Visit


@pytest.mark.parametrize("said", ["পিএইচসি", "পিএইচসিতে", "পি এইচ সি", "পি এইচ সি-তে", "পি এইচ সি তে", "পিএইচসি-তে"])
def test_every_written_form_of_phc_is_phc(bn, said):
    assert contains(said, "PHC", bn)


@pytest.mark.parametrize("said", ["সিএইচসি", "সিএইচসিতে", "সি এইচ সি-তে"])
def test_chc_forms_are_chc_not_phc(bn, said):
    assert contains(said, "CHC", bn) and not contains(said, "PHC", bn)


def test_a_similar_word_is_not_phc(bn):
    assert not contains("পিএইচডি", "PHC", bn)   # PhD


def test_the_referral_heard_as_one_word_is_confirmed(bn):
    # integration test: "পিএইচসিতে" left PHC flagged, so the referral was asked a second time
    heard = "রহিম ভাইয়ের মেয়ের জ্বর পিএইচসিতে পাঠিয়েছি"
    sick = Entry(type="sick_referral", referred_to=Field(value="PHC", evidence="পিএইচসিতে", confidence=1.0, source="extracted"))
    v = validate_visit(Visit(worker_id="demo-asha-3", language="bn", transcript=[heard], entries=[sick]), bn)
    assert v.entries[0].referred_to.status == "confirmed"


def test_the_referral_answer_in_one_word_is_phc(bn):
    v = validate_visit(extract_rules(bn.scenario.step("visit_main").transcript, bn), bn)
    path = f"entries/{v.entries[0].id}/referred_to"
    result = interpret_turn_rules(v, "পিএইচসিতে", {"kind": "answer", "path": path, "attempt": 0}, bn)
    assert (result.intent, result.ops[0].value) == ("answer", "PHC")
