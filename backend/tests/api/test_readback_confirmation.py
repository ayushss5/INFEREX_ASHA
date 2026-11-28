"""Only a plain, locally classified "yes" may confirm a read-back. A model's "confirm" never authorises a save.

Gemma is MOCKED here (httpx.MockTransport) to return exactly the outputs seen in the integration test, so these
tests pin the application's handling of them; real-model behaviour is covered in tests/live.
"""
import json

import httpx
from fastapi.testclient import TestClient

from app.lang.packs import load_pack
from app.main import create_app
from app.providers.extract_ollama import OllamaExtractor


def gemma_turn(intent, ops=(), calls=None):
    """A Gemma that answers every /api/chat with this TurnDraft; `calls` collects the chat requests it received."""
    def handler(r):
        if r.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:latest"}]})
        if r.url.path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        if calls is not None:
            calls.append(json.loads(r.content))
        draft = {"intent": intent, "ops": [{"op": "set", "path": p, "value": v, "evidence": e} for p, v, e in ops]}
        return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(draft, ensure_ascii=False)},
                                         "done": True, "total_duration": 1_000_000})
    return OllamaExtractor("http://ollama:11434", "gemma4:latest", transport=httpx.MockTransport(handler))


def at_readback(settings, lang):
    """A fictional visit (rule-based extraction), the age answered, the app reading the record back."""
    c = TestClient(create_app(settings))
    worker = {"hi": "demo-asha-1", "bn": "demo-asha-3"}[lang]
    r = c.post("/api/visit/start", json={"lang": lang, "worker_id": worker, "transcript": load_pack(lang).scenario.step("visit_main").transcript}).json()
    r = c.post("/api/visit/turn", json={"lang": lang, "visit": r["visit"], "transcript": load_pack(lang).scenario.step("answer_age").transcript,
                                        "expecting": {"kind": "answer", "path": r["next"]["path"], "attempt": 0}}).json()
    assert r["next"]["kind"] == "readback"
    return c, r


def reply(c, lang, r, text, live=None, expecting=None):
    c.app.state.providers.extraction_live = live
    exp = expecting or {"kind": "confirm", "attempt": 0, "readback": r["next"].get("readback_token")}
    res = c.post("/api/visit/turn", json={"lang": lang, "visit": r["visit"], "transcript": text, "expecting": exp})
    assert res.status_code == 200, res.text
    return res.json()


def test_a_garbled_no_that_gemma_calls_confirm_asks_for_yes_or_no_again(settings):
    # integration test: "नहीं, घर तेरह थे।" was heard as "नहीं घर ते रखे" and Gemma returned confirm
    c, r = at_readback(settings, "hi")
    out = reply(c, "hi", r, "नहीं घर ते रखे", gemma_turn("confirm"))
    assert out["next"]["kind"] == "repeat"            # asks for a plain yes or no again
    assert out["next"]["kind"] != "ready_to_save"
    assert out["intent"] == "unclear"
    assert out["visit"]["households_visited"]["value"] == 12
    assert out["visit"]["confirmed_at"] is None


def test_gemma_confirm_with_a_changed_value_is_a_correction_and_is_read_back_again(settings):
    c, r = at_readback(settings, "hi")
    out = reply(c, "hi", r, "नहीं, घर तेरह थे।", gemma_turn("confirm", [("households_visited", 13, "घर तेरह थे")]))
    assert out["intent"] == "correct"
    assert out["next"]["kind"] == "readback" and "13" in out["next"]["text"]
    assert out["visit"]["households_visited"]["value"] == 13
    assert out["visit"]["households_visited"]["source"] == "corrected"
    assert out["visit"]["confirmed_at"] is None


def test_bengali_correction_returned_as_confirm_is_not_saved_without_a_new_read_back(settings):
    # integration test: Gemma returned confirm together with the corrected village; the app went to saving
    c, r = at_readback(settings, "bn")
    out = reply(c, "bn", r, "না, গ্রামের নাম সোনারপুর।", gemma_turn("confirm", [("village", "সোনারপুর", "গ্রামের নাম সোনারপুর")]))
    assert out["intent"] == "correct"
    assert out["next"]["kind"] == "readback"
    assert out["visit"]["village"]["value"] == "সোনারপুর"
    assert out["visit"]["confirmed_at"] is None


def test_a_plain_yes_confirms_in_hindi_and_bengali_without_asking_the_model(settings):
    for lang, yes in (("hi", "हाँ, सही है।"), ("bn", "হ্যাঁ, ঠিক আছে।")):
        calls = []
        c, r = at_readback(settings, lang)
        out = reply(c, lang, r, yes, gemma_turn("deny", calls=calls))
        assert out["intent"] == "confirm" and out["next"]["kind"] == "ready_to_save", lang
        assert out["inference"]["engine"] == "deterministic-yes-no"
        assert calls == []                              # Gemma was not consulted for a plain yes


def test_a_plain_no_asks_what_to_change(settings):
    for lang, no in (("hi", "नहीं"), ("bn", "না")):
        c, r = at_readback(settings, lang)
        out = reply(c, lang, r, no, gemma_turn("confirm"))
        assert out["intent"] == "deny" and out["next"]["kind"] == "ask_correction", lang


def test_an_ambiguous_reply_is_never_a_confirmation(settings):
    c, r = at_readback(settings, "bn")
    out = reply(c, "bn", r, "নাথ গ্রামের নাম সোনা রহুর", gemma_turn("confirm"))
    assert out["next"]["kind"] == "repeat" and out["visit"]["confirmed_at"] is None


def test_gemma_confirm_while_a_question_is_open_does_not_skip_to_saving(settings):
    c = TestClient(create_app(settings))
    r = c.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1", "transcript": load_pack("hi").scenario.step("visit_main").transcript}).json()
    age_path = r["next"]["path"]
    out = reply(c, "hi", r, "बिल्कुल ठीक है सब", gemma_turn("confirm"), {"kind": "answer", "path": age_path, "attempt": 0})
    assert out["next"]["kind"] != "ready_to_save"
    assert out["next"]["path"] == age_path              # the open question is asked again


def test_correction_then_yes_confirms_the_corrected_record(settings):
    c, r = at_readback(settings, "hi")
    r = reply(c, "hi", r, "नहीं, घर तेरह थे।", gemma_turn("correct", [("households_visited", 13, "घर तेरह थे")]))
    assert r["next"]["kind"] == "readback"
    out = reply(c, "hi", r, "हाँ, सही है।")
    assert out["next"]["kind"] == "ready_to_save"
    assert out["visit"]["households_visited"]["value"] == 13


def test_correction_then_another_correction_reads_back_each_time(settings):
    c, r = at_readback(settings, "hi")
    r = reply(c, "hi", r, "नहीं, घर तेरह थे।", gemma_turn("correct", [("households_visited", 13, "घर तेरह थे")]))
    assert r["next"]["kind"] == "readback" and "13" in r["next"]["text"]
    r = reply(c, "hi", r, "नहीं, घर चौदह थे।", gemma_turn("confirm", [("households_visited", 14, "घर चौदह थे")]))
    assert r["next"]["kind"] == "readback" and "14" in r["next"]["text"]
    out = reply(c, "hi", r, "हाँ, सही है।")
    assert out["next"]["kind"] == "ready_to_save"
    assert [h["new"] for h in out["visit"]["history"] if h["path"] == "households_visited"] == [13, 14]
