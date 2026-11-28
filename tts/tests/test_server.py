"""The sidecar's HTTP contract, with a fake engine (no model download)."""
import io
import logging
import wave

import numpy as np
from fastapi.testclient import TestClient

from tts.server import MAX_CHARS, create_app

SECRET = "रमेश जी के बेटे की उम्र कितनी है?"


class FakeEngine:
    device, sample_rate = "cpu", 22050

    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def vocabulary(self, lang):
        return None

    def synthesize(self, sentence, lang):
        self.calls.append((sentence, lang))
        if self.fail:
            raise RuntimeError("boom " + sentence)          # an exception that quotes the text must not reach a log
        return np.full(2205, 0.1, dtype=np.float32)


def client(engine=None, *, fail_load=False, languages=("hi", "bn", "en")):
    def loader(langs):
        if fail_load:
            raise MemoryError()
        return engine or FakeEngine()
    return TestClient(create_app(loader, background=False, languages=languages))


def test_health_once_loaded():
    with client() as c:
        h = c.get("/health").json()
    assert h["ok"] is True and h["loaded"] is True and h["languages"] == ["hi", "bn", "en"]
    assert h["sample_rate"] == 22050 and h["model"].startswith("AI4Bharat/Indic-TTS")


def test_synthesis_returns_a_mono_16_bit_wav_with_timings():
    engine = FakeEngine()
    with client(engine) as c:
        r = c.post("/synthesize", json={"text": "आपने रामपुर में 12 घर देखे। क्या सब सही है?", "lang": "hi"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(r.content)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 22050)
    assert float(r.headers["x-audio-seconds"]) > 0.2 and "x-synthesis-seconds" in r.headers
    assert len(engine.calls) == 2 and all(lang == "hi" for _, lang in engine.calls)     # one call per sentence


def test_unsupported_language_is_422_and_only_that():
    with client(languages=("hi",)) as c:
        assert c.post("/synthesize", json={"text": "Hello", "lang": "en"}).status_code == 422
        assert c.post("/synthesize", json={"text": "Hello", "lang": "fr"}).status_code == 422


def test_bad_requests_are_400():
    with client() as c:
        assert c.post("/synthesize", json={"text": "   ", "lang": "hi"}).status_code == 400
        assert c.post("/synthesize", json={"text": "क" * (MAX_CHARS + 1), "lang": "hi"}).status_code == 400
        assert c.post("/synthesize", json={"lang": "hi"}).status_code == 400
        assert c.post("/synthesize", json={"text": "???", "lang": "hi"}).status_code == 400


def test_not_loaded_is_503_with_the_reason():
    with client(fail_load=True) as c:
        h = c.get("/health").json()
        r = c.post("/synthesize", json={"text": SECRET, "lang": "hi"})
    assert h["ok"] is False and h["loaded"] is False and h["detail"]
    assert r.status_code == 503 and r.json()["detail"] == h["detail"]


def test_a_model_failure_is_500_and_the_text_never_reaches_the_log(caplog):
    caplog.set_level(logging.DEBUG)
    with client(FakeEngine(fail=True)) as c:
        r = c.post("/synthesize", json={"text": SECRET, "lang": "hi"})
    assert r.status_code == 500 and SECRET not in r.text
    assert SECRET not in caplog.text and "रमेश" not in caplog.text


def test_a_successful_request_logs_counts_not_text(caplog):
    caplog.set_level(logging.DEBUG)
    with client() as c:
        assert c.post("/synthesize", json={"text": SECRET, "lang": "hi"}).status_code == 200
    assert "रमेश" not in caplog.text and "chars" in caplog.text


def test_an_api_key_protects_synthesis_but_not_health(monkeypatch):
    monkeypatch.setenv("TTS_API_KEY", "k-tts")
    with client() as c:
        assert c.get("/health").status_code == 200
        assert c.post("/synthesize", json={"text": "नमस्ते", "lang": "hi"}).status_code == 401
        assert c.post("/synthesize", json={"text": "नमस्ते", "lang": "hi"}, headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert c.post("/synthesize", json={"text": "नमस्ते", "lang": "hi"}, headers={"Authorization": "Bearer k-tts"}).status_code == 200
