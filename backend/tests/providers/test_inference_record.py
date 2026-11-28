"""Per-request inference records (MOCKED Ollama via httpx.MockTransport — these prove the bookkeeping, not real
inference; real-model evidence is in tests/live). The record must never call a non-Gemma result a Gemma result."""
import json
import logging

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.extract_ollama import OllamaExtractor

GOOD = {"village": {"value": "रामपुर", "evidence": "रामपुर में", "confidence": 0.95},
        "households_visited": {"value": 12, "evidence": "बारह घर", "confidence": 0.9}, "entries": []}
TEXT = "आज रामपुर में बारह घर गई।"


def ollama(content=None, fail=False):
    def handler(r):
        if r.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:latest"}]})
        if r.url.path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        if fail:
            raise httpx.ConnectError("refused")
        body = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
        return httpx.Response(200, json={"message": {"role": "assistant", "content": body}, "done": True,
                                         "total_duration": 1_500_000_000, "load_duration": 0})
    return OllamaExtractor("http://ollama:11434", "gemma4:latest", transport=httpx.MockTransport(handler))


def client(settings, live=None):
    c = TestClient(create_app(settings))
    c.app.state.providers.extraction_live = live
    return c


def start(c, *, demo=False):
    return c.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1", "transcript": TEXT, "demo": demo}).json()


def test_record_for_a_completed_model_call(settings, caplog):
    caplog.set_level(logging.INFO, logger="bolo.inference")
    rec = start(client(settings, ollama(GOOD)))["inference"]
    assert len(rec["request_id"]) == 12 and rec["op"] == "extract" and rec["lang"] == "hi"
    assert (rec["provider_selected"], rec["model"], rec["engine"]) == ("ollama:gemma4:latest", "gemma4:latest", "gemma")
    assert (rec["reached_ollama"], rec["inference_completed"], rec["schema_validation"]) == (True, True, "ok")
    assert (rec["fallback"], rec["fallback_reason"]) == (False, None)
    assert rec["model_duration_ms"] == 1500 and rec["duration_ms"] >= 0
    assert rec["fields"] == {"confirmed": 2, "needs_check": 0, "missing": 0}
    line = next(r.getMessage() for r in caplog.records if r.name == "bolo.inference")
    assert rec["request_id"] in line and "रामपुर" not in line and TEXT not in line   # no patient text in logs


def test_record_when_the_model_returns_malformed_output(settings):
    rec = start(client(settings, ollama("{not json")))["inference"]
    assert rec["engine"] == "rules" and rec["fallback"] is True and rec["fallback_reason"] == "invalid model output"
    assert (rec["reached_ollama"], rec["inference_completed"], rec["schema_validation"]) == (True, True, "invalid")


def test_record_when_ollama_cannot_be_reached(settings):
    rec = start(client(settings, ollama(fail=True)))["inference"]
    assert rec["engine"] == "rules" and rec["fallback"] is True and rec["reached_ollama"] is False
    assert rec["request_sent"] is True and rec["inference_completed"] is False and rec["schema_validation"] == "not_run"


def test_record_in_demo_mode(settings):
    rec = start(client(settings, ollama(GOOD)), demo=True)["inference"]
    assert (rec["provider_selected"], rec["engine"], rec["fallback"], rec["reached_ollama"]) == ("rules", "rules", False, False)
    assert rec["request_sent"] is False


def test_plain_yes_is_not_labelled_as_gemma(settings):
    c = client(settings, ollama(GOOD))
    r = c.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1", "transcript": TEXT}).json()
    r = c.post("/api/visit/turn", json={"lang": "hi", "visit": r["visit"], "transcript": "हाँ, सही है",
                                        "expecting": {"kind": "confirm", "attempt": 0}}).json()
    rec = r["inference"]
    assert rec["op"] == "interpret" and rec["engine"] == "deterministic-yes-no"
    assert rec["reached_ollama"] is False and rec["fallback"] is False
    assert r["provider"]["extraction"] == "deterministic-yes-no"


def test_a_timeout_records_that_the_request_was_sent_but_not_answered(settings):
    import asyncio

    class Slow(OllamaExtractor):
        async def _chat(self, *a, **kw):
            from app.providers.registry import current_inference
            current_inference.get().request_sent = True
            await asyncio.sleep(1)

    c = client(settings, Slow("http://ollama:11434", "gemma4:latest", transport=ollama(GOOD).transport))
    c.app.state.providers.live_timeout_s = 0.05
    rec = start(c)["inference"]
    assert (rec["request_sent"], rec["reached_ollama"], rec["fallback"]) == (True, False, True)
    assert rec["fallback_reason"] == "timeout after 0.05 s"
