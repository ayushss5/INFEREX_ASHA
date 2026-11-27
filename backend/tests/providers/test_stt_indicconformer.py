import io
import logging
import wave

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.providers import registry
from app.providers.base import ProviderError
from app.providers.stt_indicconformer import InvalidAudio, IndicConformerSTT, UnsupportedLanguage

URL = "http://asr.local:8765"
TRANSCRIPT = "रामपुर में बारह घर गई"
HEALTH = {"ok": True, "model": "ai4bharat/indic-conformer-600m-multilingual", "languages": ["hi", "bn", "ta"],
          "loaded": True, "detail": None}


def wav_bytes(seconds: float = 1.0, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x01" * int(seconds * rate))
    return buf.getvalue()


def make(handler):
    seen = []

    def wrapped(request: httpx.Request):
        seen.append(request)
        return handler(request)

    return IndicConformerSTT(URL, 5.0, transport=httpx.MockTransport(wrapped)), seen


def ok_transcript(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"text": TRANSCRIPT, "lang": "hi", "seconds": 1.0})


def test_identity():
    stt = IndicConformerSTT(URL, 5.0)
    assert stt.name == "ai4bharat-indicconformer"
    assert stt.live is True
    assert stt.supported_languages == ()


async def test_request_is_multipart_with_wav_and_lang():
    stt, seen = make(ok_transcript)
    audio = wav_bytes()
    await stt.transcribe(audio, "hi")
    req = seen[0]
    assert req.method == "POST" and str(req.url) == f"{URL}/transcribe"
    assert req.headers["content-type"].startswith("multipart/form-data")
    body = req.content
    assert b'name="lang"' in body and b"\r\n\r\nhi\r\n" in body
    assert b'name="audio"' in body and b"Content-Type: audio/wav" in body
    assert audio in body


async def test_success_returns_text():
    stt, _ = make(ok_transcript)
    assert await stt.transcribe(wav_bytes(), "hi") == TRANSCRIPT


async def test_success_strips_whitespace():
    stt, _ = make(lambda r: httpx.Response(200, json={"text": f"  {TRANSCRIPT}\n", "lang": "hi", "seconds": 1.0}))
    assert await stt.transcribe(wav_bytes(), "hi") == TRANSCRIPT


async def test_trailing_slash_in_url_is_ignored():
    seen = []
    stt = IndicConformerSTT(URL + "/", 5.0, transport=httpx.MockTransport(lambda r: seen.append(r) or ok_transcript(r)))
    await stt.transcribe(wav_bytes(), "hi")
    assert seen[0].url.path == "/transcribe"


async def test_422_raises_unsupported_language():
    stt, _ = make(lambda r: httpx.Response(422, json={"detail": "language 'en' is not supported"}))
    with pytest.raises(UnsupportedLanguage) as info:
        await stt.transcribe(wav_bytes(), "en")
    assert isinstance(info.value, ProviderError)
    assert info.value.lang == "en"


@pytest.mark.parametrize("status", [400, 413])
async def test_rejected_audio_raises_invalid_audio(status):
    stt, _ = make(lambda r: httpx.Response(status, json={"detail": "audio is longer than 30 s"}))
    with pytest.raises(InvalidAudio) as info:
        await stt.transcribe(wav_bytes(), "hi")
    assert isinstance(info.value, ProviderError) and not isinstance(info.value, UnsupportedLanguage)


@pytest.mark.parametrize("status", [500, 502, 503])
async def test_server_errors_raise_provider_error(status):
    stt, _ = make(lambda r: httpx.Response(status, json={"detail": "model is not loaded"}))
    with pytest.raises(ProviderError) as info:
        await stt.transcribe(wav_bytes(), "hi")
    assert not isinstance(info.value, (UnsupportedLanguage, InvalidAudio))


async def test_timeout_raises_provider_error():
    def slow(request):
        raise httpx.ReadTimeout("timed out", request=request)

    stt, _ = make(slow)
    with pytest.raises(ProviderError):
        await stt.transcribe(wav_bytes(), "hi")


async def test_connection_refused_raises_provider_error():
    def down(request):
        raise httpx.ConnectError("refused", request=request)

    stt, _ = make(down)
    with pytest.raises(ProviderError):
        await stt.transcribe(wav_bytes(), "hi")


@pytest.mark.parametrize("body", [b"not json", b'{"no_text": 1}', b'{"text": 5}'])
async def test_malformed_response_raises_provider_error(body):
    stt, _ = make(lambda r: httpx.Response(200, content=body, headers={"content-type": "application/json"}))
    with pytest.raises(ProviderError):
        await stt.transcribe(wav_bytes(), "hi")


async def test_uses_configured_timeout():
    seen = []
    stt = IndicConformerSTT(URL, 42.0, transport=httpx.MockTransport(lambda r: seen.append(r) or ok_transcript(r)))
    await stt.transcribe(wav_bytes(), "hi")
    assert seen[0].extensions["timeout"]["read"] == 42.0


async def test_transcript_and_audio_never_logged(caplog):
    caplog.set_level(logging.DEBUG)
    stt, _ = make(ok_transcript)
    await stt.transcribe(wav_bytes(), "hi")
    failing, _ = make(lambda r: httpx.Response(503, json={"detail": TRANSCRIPT}))
    with pytest.raises(ProviderError) as info:
        await failing.transcribe(wav_bytes(), "hi")
    assert TRANSCRIPT not in caplog.text
    assert TRANSCRIPT not in str(info.value)


# --- availability probe ---

async def test_available_true_when_ok_and_loaded_and_records_languages():
    stt, seen = make(lambda r: httpx.Response(200, json=HEALTH))
    assert await stt.available() is True
    assert seen[0].method == "GET" and seen[0].url.path == "/health"
    assert seen[0].extensions["timeout"]["read"] == 1.0
    assert stt.supported_languages == ("hi", "bn", "ta")


@pytest.mark.parametrize("health", [
    {**HEALTH, "loaded": False, "detail": "loading model"},
    {**HEALTH, "ok": False, "loaded": False, "detail": "HF_TOKEN is not set"},
    {"unexpected": True},
])
async def test_available_false_when_not_ready(health):
    stt, _ = make(lambda r: httpx.Response(200, json=health))
    assert await stt.available() is False


async def test_available_false_when_sidecar_down():
    def down(request):
        raise httpx.ConnectError("refused", request=request)

    stt, _ = make(down)
    assert await stt.available() is False
    assert stt.supported_languages == ()


async def test_available_false_on_non_json():
    stt, _ = make(lambda r: httpx.Response(200, content=b"<html>"))
    assert await stt.available() is False


async def test_available_is_cached_for_30_seconds(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("app.providers.stt_indicconformer.time.monotonic", lambda: clock[0])
    stt, seen = make(lambda r: httpx.Response(200, json=HEALTH))
    assert await stt.available() is True
    clock[0] += 29
    assert await stt.available() is True
    assert len(seen) == 1
    clock[0] += 2
    assert await stt.available() is True
    assert len(seen) == 2


async def test_negative_result_is_cached_too(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("app.providers.stt_indicconformer.time.monotonic", lambda: clock[0])
    stt, seen = make(lambda r: httpx.Response(200, json={**HEALTH, "loaded": False}))
    assert await stt.available() is False
    assert await stt.available() is False
    assert len(seen) == 1


async def test_503_from_transcribe_marks_unavailable(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("app.providers.stt_indicconformer.time.monotonic", lambda: clock[0])

    def handler(request):
        if request.url.path == "/health":
            return httpx.Response(200, json=HEALTH)
        return httpx.Response(503, json={"detail": "model is not loaded"})

    stt, seen = make(handler)
    assert await stt.available() is True
    with pytest.raises(ProviderError):
        await stt.transcribe(wav_bytes(), "hi")
    assert await stt.available() is False
    assert [r.url.path for r in seen] == ["/health", "/transcribe"]


# --- registry wiring ---

def test_registry_without_asr_url_keeps_demo_stt(monkeypatch):
    monkeypatch.delenv("ASR_URL", raising=False)
    providers = registry.resolve(Settings(database_url="sqlite://", demo_seed=False))
    assert providers.stt_live is None
    assert providers.scripted_stt.name == "scripted"


def test_registry_with_asr_url_wires_indicconformer():
    providers = registry.resolve(Settings(database_url="sqlite://", demo_seed=False, asr_url=URL, asr_timeout_s=12.5))
    stt = providers.stt_live
    assert isinstance(stt, IndicConformerSTT)
    assert stt.url == URL and stt.timeout_s == 12.5
    assert providers.extraction_live is None and providers.tts_live is None


def test_registry_asr_url_from_environment(monkeypatch):
    monkeypatch.setenv("ASR_URL", URL)
    providers = registry.resolve(Settings(database_url="sqlite://", demo_seed=False))
    assert isinstance(providers.stt_live, IndicConformerSTT)


def test_registry_leaves_extraction_wiring_alone():
    providers = registry.resolve(Settings(database_url="sqlite://", demo_seed=False, asr_url=URL,
                                          ollama_url="http://ollama:11434", gemma_enabled=True))
    assert isinstance(providers.stt_live, IndicConformerSTT)
    assert providers.extraction_live is not None and providers.extraction_live.name.startswith("ollama:")


# --- through the existing API ---

def _app_with(settings, handler):
    app = create_app(settings)
    app.state.providers.stt_live = IndicConformerSTT(URL, 5.0, transport=httpx.MockTransport(handler))
    return TestClient(app)


def sidecar(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=HEALTH) if request.url.path == "/health" else ok_transcript(request)


def test_api_transcribe_uses_sidecar(settings):
    client = _app_with(settings, sidecar)
    r = client.post("/api/transcribe", data={"lang": "hi"}, files={"audio": ("a.wav", wav_bytes(), "audio/wav")})
    assert r.status_code == 200
    assert r.json() == {"transcript": TRANSCRIPT, "provider": "ai4bharat-indicconformer"}


def test_api_capabilities_reports_live_stt_only_when_sidecar_ready(settings):
    def stt_caps(client):
        stt = client.get("/api/capabilities").json()["stt"]
        return stt["provider"], stt["live"]

    assert stt_caps(_app_with(settings, lambda r: httpx.Response(200, json=HEALTH))) == ("ai4bharat-indicconformer", True)
    loading = _app_with(settings, lambda r: httpx.Response(200, json={**HEALTH, "loaded": False}))
    assert stt_caps(loading) == ("scripted", False)
