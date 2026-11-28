"""An unsure answer is asked again in its own words: be exact, or say you do not know (not "I didn't understand")."""
from datetime import datetime, timezone

from app.engine.patch import apply_patch
from app.engine.planner import plan_next
from app.engine.rules import extract_rules
from app.engine.validate import validate_visit
from app.schemas import PatchOp

NOW = datetime(2026, 11, 28, tzinfo=timezone.utc)


def after_reply(pack, reply, attempt=0):
    v = validate_visit(extract_rules(pack.scenario.step("visit_main").transcript, pack), pack)
    path = f"entries/{v.entries[0].id}/age_years"
    v = apply_patch(v, [PatchOp(op="set", path=path, value=7, evidence=reply)], "clarified", NOW)
    v.transcript.append(reply)
    return plan_next(validate_visit(v, pack), pack, {"kind": "answer", "path": path, "attempt": attempt}, "answer")


def test_hindi_unsure_age_is_asked_again_asking_for_an_exact_answer(hi):
    nxt = after_reply(hi, "शायद सात साल")
    assert nxt.kind == "repeat"
    assert nxt.text == "ठीक-ठीक बताइए — रमेश जी के बेटे की उम्र कितनी है? पक्का न पता हो तो 'पता नहीं' कहिए।"


def test_bengali_unsure_age_is_asked_again_asking_for_an_exact_answer(bn):
    nxt = after_reply(bn, "মনে হয় সাত বছর")
    assert nxt.kind == "repeat"
    assert nxt.text == "ঠিক করে বলুন — রহিম ভাই-এর মেয়ের বয়স কত? নিশ্চিত না হলে 'জানি না' বলুন।"


def test_an_unclear_reply_keeps_the_sorry_wording(hi):
    v = validate_visit(extract_rules(hi.scenario.step("visit_main").transcript, hi), hi)
    path = f"entries/{v.entries[0].id}/age_years"
    nxt = plan_next(v, hi, {"kind": "answer", "path": path, "attempt": 0}, "unclear")
    assert nxt.text == "माफ़ कीजिए, समझ नहीं आया। रमेश जी के बेटे की उम्र कितनी है?"


def test_a_second_unsure_answer_brings_the_picker_with_dont_know(hi):
    nxt = after_reply(hi, "शायद सात साल", attempt=1)
    assert nxt.kind == "picker" and nxt.picker == "number"
