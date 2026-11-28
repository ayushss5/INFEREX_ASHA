"""The client for the AI4Bharat text-to-speech sidecar (tts/), tested against its HTTP contract."""
import json

import httpx
import pytest

from app.providers.base import ProviderError
from app.providers.tts_ai4bharat import AI4BharatTTS, SpeechUnsupportedLanguage

URL = "http://tts.local:8766"
TEXT = "रमेश जी के बेटे की उम्र कितनी है?"
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 28
HEALTH = {"ok": True, "model": "ai4bharat/indic-parler-tts", "languages": ["hi", "bn", "en"], "loaded": True,
          "detail": None, "device": "mps", "sample_rate": 44100}


def make(handler, health=HEALTH):
    seen = []

    def wrapped(request: httpx.Request):
        seen.append(request)
        if request.url.path == "/health":
            return httpx.Response(200, json=health) if isinstance(health, dict) else health(request)
        return handler(request)

    return AI4BharatTTS(URL, 30.0, transport=httpx.MockTransport(wrapped)), seen


def ok_audio(request):
    return httpx.Response(200, content=WAV, headers={"content-type": "audio/wav"})


async def test_available_reads_health_and_languages():
    tts, _ = make(ok_audio)
    assert await tts.available() is True
    assert tts.supported_languages == ("hi", "bn", "en")
    assert tts.model == "ai4bharat/indic-parler-tts"


async def test_not_available_until_the_model_is_loaded():
    tts, _ = make(ok_audio, health={**HEALTH, "loaded": False, "detail": "model is loading"})
    assert await tts.available() is False
    assert (await tts.status())["detail"] == "model is loading"


async def test_not_available_when_the_sidecar_is_down():
    def down(request):
        raise httpx.ConnectError("refused")
    tts, _ = make(ok_audio, health=down)
    assert await tts.available() is False
    status = await tts.status()
    assert status["ok"] is False and "not reachable" in status["detail"]


async def test_speak_posts_json_and_returns_the_wav():
    tts, seen = make(ok_audio)
    assert await tts.speak(TEXT, "hi") == WAV
    req = [r for r in seen if r.url.path == "/synthesize"][0]
    assert req.method == "POST" and json.loads(req.content) == {"text": TEXT, "lang": "hi"}


async def test_unsupported_language_is_its_own_error():
    tts, _ = make(lambda r: httpx.Response(422, json={"detail": "x"}))
    with pytest.raises(SpeechUnsupportedLanguage):
        await tts.speak(TEXT, "en")


@pytest.mark.parametrize("status", [400, 500, 503])
async def test_other_failures_raise_without_the_text(status):
    tts, _ = make(lambda r: httpx.Response(status, json={"detail": "x"}))
    with pytest.raises(ProviderError) as err:
        await tts.speak(TEXT, "hi")
    assert TEXT not in str(err.value) and "रमेश" not in str(err.value)


async def test_a_non_wav_body_is_a_failure():
    tts, _ = make(lambda r: httpx.Response(200, content=b"{}", headers={"content-type": "application/json"}))
    with pytest.raises(ProviderError):
        await tts.speak(TEXT, "hi")


async def test_a_503_marks_the_service_down_until_the_next_check():
    tts, _ = make(lambda r: httpx.Response(503, json={"detail": "loading"}))
    assert await tts.available() is True
    with pytest.raises(ProviderError):
        await tts.speak(TEXT, "hi")
    assert await tts.available() is False


async def test_connection_failure_is_a_provider_error():
    def refuse(request):
        raise httpx.ConnectError("refused")
    tts, _ = make(refuse)
    with pytest.raises(ProviderError):
        await tts.speak(TEXT, "hi")
