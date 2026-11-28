"""A hedged answer to a question is asked again, not read back as fact (Gemma MOCKED: it quotes only the number)."""
from fastapi.testclient import TestClient

from app.main import create_app
from tests.api.test_readback_confirmation import gemma_turn


def age_question(settings, lang):
    c = TestClient(create_app(settings))
    worker = {"hi": "demo-asha-1", "bn": "demo-asha-3"}[lang]
    r = c.post("/api/visit/start", json={"lang": lang, "worker_id": worker, "demo": True, "clip_id": "visit_main"}).json()
    assert r["next"]["path"].endswith("/age_years")
    return c, r


def answer(c, lang, r, text, evidence):
    path = r["next"]["path"]
    c.app.state.providers.extraction_live = gemma_turn("answer", [(path, 7, evidence)])
    return c.post("/api/visit/turn", json={"lang": lang, "visit": r["visit"], "transcript": text,
                                           "expecting": {"kind": "answer", "path": path, "attempt": 0}}).json()


def test_hedged_hindi_age_is_asked_again(settings):
    c, r = age_question(settings, "hi")
    out = answer(c, "hi", r, "शायद सात साल", "सात साल")
    assert out["visit"]["entries"][0]["age_years"]["status"] == "needs_check"
    assert out["next"]["kind"] == "repeat" and out["next"]["path"] == r["next"]["path"]


def test_hedged_bengali_age_is_asked_again(settings):
    c, r = age_question(settings, "bn")
    out = answer(c, "bn", r, "মনে হয় সাত বছর", "সাত বছর")
    assert out["visit"]["entries"][0]["age_years"]["status"] == "needs_check"
    assert out["next"]["kind"] == "repeat"


def test_a_clear_answer_after_a_hedged_one_is_read_back(settings):
    c, r = age_question(settings, "hi")
    out = answer(c, "hi", r, "शायद सात साल", "सात साल")
    path = r["next"]["path"]
    c.app.state.providers.extraction_live = gemma_turn("answer", [(path, 7, "सात साल")])
    out = c.post("/api/visit/turn", json={"lang": "hi", "visit": out["visit"], "transcript": "सात साल",
                                          "expecting": {"kind": "answer", "path": path, "attempt": 1}}).json()
    assert out["visit"]["entries"][0]["age_years"]["status"] == "confirmed"
    assert out["next"]["kind"] == "readback"
