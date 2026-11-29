"""Spoken questions and read-backs through the live text-to-speech provider. Speech never changes the visit, never
blocks it, and the app never links to audio it cannot produce."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.base import ProviderError

REPORT = "आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।"
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 28


class FakeTTS:
    name = "ai4bharat-tts"
    live = True

    def __init__(self, languages=("hi", "bn", "en"), up=True, fail=False, delay=0.0):
        self.supported_languages, self.up, self.fail, self.delay = tuple(languages), up, fail, delay
        self.calls: list[tuple[str, str]] = []

    async def available(self):
        return self.up

    async def status(self):
        return {"ok": self.up, "configured": True, "provider": self.name, "model": "fake",
                "languages": list(self.supported_languages), "detail": None if self.up else "down"}

    async def speak(self, text, lang):
        self.calls.append((text, lang))
        await asyncio.sleep(self.delay)
        if self.fail:
            raise ProviderError("tts: HTTP 500")
        return WAV


@pytest.fixture
def make_client(settings):
    clients = []

    def make(tts=None):
        app = create_app(settings)
        app.state.providers.tts_live = tts
        c = TestClient(app)
        c.__enter__()                      # one event loop for the client's life, as under uvicorn
        clients.append(c)
        return c
    yield make
    for c in clients:
        c.__exit__(None, None, None)


def start(c, lang="hi", transcript=REPORT):
    r = c.post("/api/visit/start", json={"lang": lang, "worker_id": "demo-asha-1", "transcript": transcript, "source": "typed"})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_question_comes_with_audio_from_the_live_voice(make_client):
    tts = FakeTTS()
    c = make_client(tts)
    body = start(c)
    url = body["next"]["audio_url"]
    assert url and "रमेश" not in url and "%" not in url          # a hash, never the text
    r = c.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content == WAV
    assert tts.calls == [(body["next"]["text"], "hi")]


def test_live_speech_does_not_use_a_prerecorded_demo_clip(make_client, monkeypatch, tmp_path):
    tts = FakeTTS()
    c = make_client(tts)
    clip = tmp_path / "prompt.mp3"
    clip.write_bytes(b"demo audio")
    monkeypatch.setattr(c.app.state.providers.prerecorded, "clip_path", lambda key, lang: clip)
    live = start(c)["next"]["audio_url"]
    explicit_demo = c.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1",
                                                   "transcript": REPORT, "demo": True}).json()["next"]["audio_url"]
    assert c.get(live).content == WAV
    assert explicit_demo.endswith("?demo=1")
    assert c.get(explicit_demo).content == b"demo audio"


def test_synthesis_starts_when_the_question_is_planned_and_is_done_once(make_client):
    tts = FakeTTS(delay=0.2)
    c = make_client(tts)
    body = start(c)
    assert tts.calls == [(body["next"]["text"], "hi")]          # already started: the audio is ready sooner
    for _ in range(2):
        assert c.get(body["next"]["audio_url"]).content == WAV
    assert len(tts.calls) == 1                                  # cached, not synthesised again


def test_no_audio_link_without_a_voice(make_client):
    c = make_client(None)
    assert start(c)["next"]["audio_url"] is None


def test_no_audio_link_while_the_voice_is_down(make_client):
    c = make_client(FakeTTS(up=False))
    assert start(c)["next"]["audio_url"] is None


def test_no_audio_link_in_a_language_the_voice_cannot_speak(make_client):
    c = make_client(FakeTTS(languages=("hi",)))
    assert start(c, lang="hi")["next"]["audio_url"]
    en = start(c, lang="en", transcript="Today I visited twelve houses in Rampur.")
    assert en["next"]["audio_url"] is None


def test_a_failed_synthesis_is_503_and_the_visit_goes_on(make_client):
    c = make_client(FakeTTS(fail=True))
    body = start(c)
    r = c.get(body["next"]["audio_url"])
    assert r.status_code == 503 and "text" in r.json()["detail"]
    nxt = c.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "transcript": "सात साल", "source": "typed",
                                          "expecting": {"kind": "answer", "path": body["next"]["path"], "attempt": 0}})
    assert nxt.status_code == 200 and nxt.json()["next"]["kind"] == "readback"


def test_unknown_speech_key_is_404(make_client):
    c = make_client(FakeTTS())
    assert c.get("/api/speak/hi/0123456789abcdef").status_code == 404


def test_restored_question_can_prepare_its_audio_on_a_new_server(make_client):
    question = start(make_client(FakeTTS()))["next"]
    c = make_client(FakeTTS())
    assert c.get(question["audio_url"]).status_code == 404
    prepared = c.post("/api/speech/prepare", json={"lang": "hi", "text": question["text"]})
    assert prepared.json()["audio_url"] != question["audio_url"]
    audio = c.get(prepared.json()["audio_url"], headers={"Range": "bytes=0-1"})
    assert audio.status_code == 206
    assert audio.headers["content-range"] == f"bytes 0-1/{len(WAV)}"
    assert audio.headers["cache-control"] == "no-store"
    assert audio.content == WAV[:2]


def test_live_questions_from_separate_visits_do_not_share_an_audio_url(make_client):
    c = make_client(FakeTTS())
    first = start(c)["next"]
    second = start(c)["next"]
    assert first["text"] == second["text"] and first["audio_url"] != second["audio_url"]
    assert c.get(first["audio_url"]).content == c.get(second["audio_url"]).content == WAV


def test_the_read_back_is_spoken_too(make_client):
    tts = FakeTTS()
    c = make_client(tts)
    body = start(c)
    nxt = c.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "transcript": "सात साल", "source": "typed",
                                          "expecting": {"kind": "answer", "path": body["next"]["path"], "attempt": 0}}).json()
    assert nxt["next"]["kind"] == "readback" and nxt["next"]["audio_url"]
    assert c.get(nxt["next"]["audio_url"]).status_code == 200
    assert (nxt["next"]["text"], "hi") in tts.calls
