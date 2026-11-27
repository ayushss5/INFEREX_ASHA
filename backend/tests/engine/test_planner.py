from datetime import datetime, timezone

import pytest

from app.engine.patch import apply_patch
from app.engine.planner import plan_next, readback, render
from app.engine.rules import extract_rules
from app.engine.validate import validate_visit
from app.schemas import PatchOp

NOW = datetime(2026, 11, 27, tzinfo=timezone.utc)


@pytest.fixture
def visit(hi):
    return validate_visit(extract_rules(hi.scenario.step("visit_main").transcript, hi, worker_id="w"), hi)


def answered(visit, hi, utterance="सात साल।", value=7, source="clarified"):
    path = f"entries/{visit.entries[0].id}/age_years"
    v = apply_patch(visit, [PatchOp(op="set", path=path, value=value, evidence=utterance)], source, NOW)
    v.transcript.append(utterance)
    return validate_visit(v, hi)


def test_first_question_is_missing_age(visit, hi):
    nxt = plan_next(visit, hi, None, None)
    assert nxt.kind == "ask"
    assert nxt.path == f"entries/{visit.entries[0].id}/age_years"
    assert nxt.text == "रमेश जी के बेटे की उम्र कितनी है?"
    assert nxt.audio_url.startswith("/api/speak?lang=hi&text=")


def test_readback_after_answer(visit, hi):
    v = answered(visit, hi)
    nxt = plan_next(v, hi, {"kind": "answer", "path": f"entries/{v.entries[0].id}/age_years", "attempt": 0}, "answer")
    assert nxt.kind == "readback"
    assert nxt.text == ("आपने रामपुर में 12 घर देखे। रमेश जी के बेटे को 3 दिन से बुखार है, PHC भेजा। उम्र 7 साल। "
                        "1 बच्चे का measles का टीका बाकी है। क्या सब सही है?")


def test_unclear_confirm_repeats_then_picker(visit, hi):
    v = answered(visit, hi)
    first = plan_next(v, hi, {"kind": "confirm", "attempt": 0}, "unclear")
    assert first.kind == "repeat" and first.text == hi.prompts["repeat_yes_no"]
    second = plan_next(v, hi, {"kind": "confirm", "attempt": 1}, "unclear")
    assert second.kind == "picker" and second.picker == "choice" and second.choices == ["हाँ", "नहीं"]


def test_unclear_answer_repeats_question_then_number_picker(visit, hi):
    path = f"entries/{visit.entries[0].id}/age_years"
    first = plan_next(visit, hi, {"kind": "answer", "path": path, "attempt": 0}, "unclear")
    assert first.kind == "repeat" and first.path == path
    assert first.text == "माफ़ कीजिए, समझ नहीं आया। रमेश जी के बेटे की उम्र कितनी है?"
    second = plan_next(visit, hi, {"kind": "answer", "path": path, "attempt": 1}, "unclear")
    assert second.kind == "picker" and second.picker == "number" and second.path == path


def test_invalid_answer_counts_as_attempt(visit, hi):
    v = answered(visit, hi, "तीन सौ", 300)
    path = f"entries/{v.entries[0].id}/age_years"
    nxt = plan_next(v, hi, {"kind": "answer", "path": path, "attempt": 0}, "answer")
    assert nxt.kind == "repeat" and nxt.path == path


def test_dont_know_moves_on_and_readback_says_unknown(visit, hi):
    v = answered(visit, hi, "पता नहीं।", None, "picker")
    nxt = plan_next(v, hi, {"kind": "answer", "path": f"entries/{v.entries[0].id}/age_years", "attempt": 0}, "dont_know")
    assert nxt.kind == "readback"
    assert "उम्र पता नहीं।" in nxt.text


def test_deny_asks_for_correction(visit, hi):
    nxt = plan_next(answered(visit, hi), hi, {"kind": "confirm", "attempt": 0}, "deny")
    assert nxt.kind == "ask_correction" and nxt.text == hi.prompts["ask_correction"]


def test_confirm_ready_to_save(visit, hi):
    assert plan_next(answered(visit, hi), hi, {"kind": "confirm", "attempt": 0}, "confirm").kind == "ready_to_save"


def test_render_missing_param_is_unknown(hi):
    assert render(hi, "readback.households", village="रामपुर") == "आपने रामपुर में ? घर देखे।"


def test_readback_plural(visit, hi):
    v = answered(visit, hi)
    v.entries[1].count.value = 2
    assert "2 बच्चों का measles का टीका बाकी है।" in readback(v, hi)
