import io
import logging
import wave

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.stt_indicconformer import IndicConformerSTT

HEALTH = {"ok": True, "model": "m", "languages": ["hi", "bn", "ta"], "loaded": True, "detail": None}
SECRET_TEXT = "रामपुर में बारह घर"


def wav():
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\x00\x01" * 16000)
    return b.getvalue()


def client_with(settings, transcribe_status=200, health=HEALTH, transcript=SECRET_TEXT):
    def handler(r):
        if r.url.path == "/health":
            return httpx.Response(200, json=health)
        if transcribe_status == 200:
            return httpx.Response(200, json={"text": transcript, "lang": "hi", "seconds": 1.0})
        return httpx.Response(transcribe_status, json={"detail": "x"})

    app = create_app(settings)
    app.state.providers.stt_live = IndicConformerSTT("http://asr", 5, transport=httpx.MockTransport(handler))
    return TestClient(app)


def post(c, lang="hi"):
    return c.post("/api/transcribe", data={"lang": lang}, files={"audio": ("a.wav", wav(), "audio/wav")})


def test_live_ok(settings):
    r = post(client_with(settings))
    assert r.status_code == 200 and r.json()["transcript"] == SECRET_TEXT


def test_empty_recognition_never_returns_a_successful_transcript(settings):
    r = post(client_with(settings, transcript="  "))
    assert r.status_code == 422 and "transcript" not in r.json()


def test_not_loaded_is_503_before_sending_audio(settings):
    r = post(client_with(settings, health={**HEALTH, "loaded": False}))
    assert r.status_code == 503 and "type the visit" in r.json()["detail"]


def test_language_not_in_sidecar_list_is_422(settings):
    assert post(client_with(settings), lang="en").status_code == 422


def test_english_provider_is_named_and_indic_stays_available(settings):
    english = {"loaded": True, "provider": "faster-whisper", "model": "whisper", "detail": None}
    c = client_with(settings, health={**HEALTH, "languages": ["hi", "bn", "en"], "english": english})
    assert post(c, lang="en").json()["provider"] == "faster-whisper"
    assert post(c, lang="bn").json()["provider"] == "ai4bharat-indicconformer"
    assert c.get("/api/capabilities").json()["services"]["asr"]["english"] == english


def test_english_review_hints_leave_the_recognized_words_unchanged(settings):
    english = {"loaded": True, "provider": "faster-whisper", "model": "whisper", "detail": None}
    config = {**HEALTH, "languages": ["hi", "bn", "en"], "english": english}
    c = client_with(settings, health=config, transcript="NO FAVOR.")
    assert post(c, lang="en").json() == {
        "transcript": "NO FAVOR.", "provider": "faster-whisper", "review": ["NO FAVOR"],
    }
    normal = client_with(settings, health=config, transcript="No fever.")
    assert post(normal, lang="en").json() == {"transcript": "No fever.", "provider": "faster-whisper"}


def test_unavailable_english_is_503_and_does_not_disable_hindi(settings):
    c = client_with(settings, health={**HEALTH, "english": {"loaded": False}})
    assert post(c, lang="en").status_code == 503
    assert post(c, lang="hi").status_code == 200


def test_sidecar_422_is_422(settings):
    assert post(client_with(settings, transcribe_status=422)).status_code == 422


def test_sidecar_400_is_422_bad_recording(settings):
    r = post(client_with(settings, transcribe_status=400))
    assert r.status_code == 422 and "record again" in r.json()["detail"]


def test_sidecar_failure_is_reported_and_not_logged(settings, caplog):
    caplog.set_level(logging.DEBUG)
    assert post(client_with(settings, transcribe_status=500)).status_code == 502   # failed on this recording
    assert post(client_with(settings, transcribe_status=503)).status_code == 503   # the service is unavailable
    assert SECRET_TEXT not in caplog.text


def test_capabilities_expose_stt_languages(settings):
    caps = client_with(settings).get("/api/capabilities").json()
    assert caps["stt"] == {"provider": "ai4bharat-indicconformer", "live": True, "languages": ["hi", "bn"]}


def test_a_failure_on_this_recording_is_502_not_unavailable(settings):
    c = client_with(settings, transcribe_status=500)
    r = post(c)
    assert r.status_code == 502 and "try again" in r.json()["detail"]
    assert c.get("/api/capabilities").json()["services"]["asr"]["ok"] is True   # the service itself is still up
