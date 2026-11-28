import logging
import threading
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from asr.server import create_app
from asr.tests.helpers import TEXT, FakeEngine, make_wav, named_error

HEALTH_KEYS = {"ok", "model", "languages", "loaded", "detail", "device", "revision", "decoder"}


def client_for(engine=None, *, error=None, **kwargs) -> TestClient:
    def loader():
        if error is not None:
            raise error
        return engine

    return TestClient(create_app(loader, background=False, **kwargs))


@pytest.fixture
def engine():
    return FakeEngine()


@pytest.fixture
def client(engine):
    with client_for(engine) as c:
        yield c


def post(client, audio=None, **data):
    data.setdefault("lang", "hi")
    files = {"audio": ("speech.wav", make_wav(1.0) if audio is None else audio, "audio/wav")}
    return client.post("/transcribe", data=data, files=files)


# --- /health ---

def test_health_when_ready(client):
    body = client.get("/health").json()
    assert set(body) == HEALTH_KEYS
    assert body["ok"] is True and body["loaded"] is True and body["detail"] is None
    assert body["model"] == "ai4bharat/indic-conformer-600m-multilingual"
    assert body["languages"] == ["hi", "bn", "ta"]
    assert body["device"] == "cpu"
    assert body["revision"] and body["decoder"] == "ctc"


def test_english_uses_its_own_engine_and_indic_keeps_ctc():
    indic, english = FakeEngine(), FakeEngine()
    with TestClient(create_app(lambda: indic, english_loader=lambda: english, background=False)) as c:
        assert c.get("/health").json()["languages"] == ["hi", "bn", "ta", "en"]
        assert post(c, lang="en").status_code == 200
        assert post(c, lang="bn").status_code == 200
        assert english.calls[-1][1:] == ("en", "faster-whisper")
        assert indic.calls[-1][1:] == ("bn", "ctc")


def test_english_load_failure_does_not_disable_indic():
    def unavailable():
        raise FileNotFoundError("missing model")

    with TestClient(create_app(lambda: FakeEngine(), english_loader=unavailable, background=False)) as c:
        health = c.get("/health").json()
        assert health["loaded"] and health["languages"] == ["hi", "bn", "ta"]
        assert not health["english"]["loaded"]
        assert post(c, lang="en").status_code == 503
        assert post(c, lang="hi").status_code == 200


def test_health_while_loading_then_ready():
    release, engine = threading.Event(), FakeEngine()

    def slow_loader():
        release.wait(5)
        return engine

    with TestClient(create_app(slow_loader, background=True)) as c:
        body = c.get("/health").json()
        assert body["ok"] is True and body["loaded"] is False and "loading" in body["detail"]
        assert post(c).status_code == 503
        release.set()
        deadline = time.monotonic() + 5
        while not c.get("/health").json()["loaded"] and time.monotonic() < deadline:
            time.sleep(0.01)
        body = c.get("/health").json()
        assert body["ok"] is True and body["loaded"] is True and body["detail"] is None and body["device"] == "cpu"
        assert post(c).status_code == 200


def test_health_when_gated_model_not_accepted(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_dummy_value_for_test")
    with client_for(error=named_error("GatedRepoError")) as c:
        body = c.get("/health").json()
    assert body["ok"] is False and body["loaded"] is False
    assert "accept" in body["detail"]
    assert "hf_dummy_value_for_test" not in str(body)


def test_health_when_no_token(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    with client_for(error=named_error("LocalTokenNotFoundError")) as c:
        assert "HF_TOKEN is not set" in c.get("/health").json()["detail"]


# --- /transcribe success ---

def test_transcribe_returns_text_lang_seconds(client, engine):
    r = post(client, audio=make_wav(1.5), lang="hi")
    assert r.status_code == 200
    assert r.json() == {"text": TEXT, "lang": "hi", "seconds": 1.5}
    samples, lang, decoder = engine.calls[0]
    assert isinstance(samples, np.ndarray) and samples.dtype == np.float32 and samples.shape == (24000,)
    assert lang == "hi" and decoder == "ctc"


@pytest.mark.parametrize("lang", ["bn", "ta"])
def test_transcribe_other_supported_languages(client, engine, lang):
    r = post(client, lang=lang)
    assert r.status_code == 200 and r.json()["lang"] == lang
    assert engine.calls[0][1] == lang


def test_rnnt_decoder_is_passed_through(client, engine):
    assert post(client, decoder="rnnt").status_code == 200
    assert engine.calls[0][2] == "rnnt"


def test_default_decoder_can_be_configured(engine, monkeypatch):
    monkeypatch.setenv("ASR_DECODER", "rnnt")
    with client_for(engine) as c:
        assert post(c).status_code == 200
    assert engine.calls[0][2] == "rnnt"


def test_stereo_upload_is_downmixed(client, engine):
    assert post(client, audio=make_wav(1.0, channels=2)).status_code == 200
    assert engine.calls[0][0].shape == (16000,)


def test_44k_upload_is_resampled(client, engine):
    pytest.importorskip("torchaudio")
    r = post(client, audio=make_wav(2.0, rate=44100))
    assert r.status_code == 200 and r.json()["seconds"] == 2.0
    assert engine.calls[0][0].shape == (32000,)


def test_empty_transcript_is_still_200(engine):
    with client_for(FakeEngine(text="")) as c:
        r = post(c)
    assert r.status_code == 200 and r.json()["text"] == ""


# --- /transcribe errors ---

@pytest.mark.parametrize("lang", ["en", "xx", "HI"])
def test_unsupported_language_is_422(client, engine, lang):
    r = post(client, lang=lang)
    assert r.status_code == 422
    assert "hi, bn, ta" in r.json()["detail"]
    assert engine.calls == []


def test_unknown_decoder_is_422(client, engine):
    r = post(client, decoder="beam")
    assert r.status_code == 422 and "ctc" in r.json()["detail"]
    assert engine.calls == []


def test_missing_fields_are_400_not_422(client):
    assert client.post("/transcribe", data={"lang": "hi"}).status_code == 400
    assert client.post("/transcribe", files={"audio": ("a.wav", make_wav(), "audio/wav")}).status_code == 400
    assert post(client, lang="").status_code == 400


def test_model_not_loaded_is_503_with_detail(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    with client_for(error=named_error("GatedRepoError")) as c:
        r = post(c)
    assert r.status_code == 503 and "HF_TOKEN is not set" in r.json()["detail"]


@pytest.mark.parametrize("audio, status", [
    (b"", 400),
    (b"definitely not audio", 400),
    (make_wav(31.0), 400),
    (b"RIFF" + b"\x00" * (2 * 1024 * 1024), 413),
])
def test_bad_audio_is_rejected_before_the_model(client, engine, audio, status):
    r = post(client, audio=audio)
    assert r.status_code == status and r.json()["detail"]
    assert engine.calls == []


def test_model_failure_is_500_without_content(caplog):
    caplog.set_level(logging.DEBUG)
    with client_for(FakeEngine(error=RuntimeError(f"failed on {TEXT}"))) as c:
        r = post(c)
    assert r.status_code == 500
    assert TEXT not in r.text and TEXT not in caplog.text


def test_transcripts_and_audio_are_never_logged(client, caplog):
    caplog.set_level(logging.DEBUG)
    assert post(client).status_code == 200
    assert TEXT not in caplog.text
    assert "transcribed" in caplog.text  # metadata only: duration, language, decoder, timing


def test_requests_are_serialised_through_the_model():
    active, peak = [0], [0]

    class SlowEngine(FakeEngine):
        def transcribe(self, samples, lang, decoder):
            active[0] += 1
            peak[0] = max(peak[0], active[0])
            time.sleep(0.05)
            active[0] -= 1
            return "ok"

    with client_for(SlowEngine()) as c:
        threads = [threading.Thread(target=post, args=(c,)) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    assert peak[0] == 1


def test_silence_is_rejected_before_the_model(client, engine):
    from asr.tests.test_audio import wav_of
    r = post(client, audio=wav_of(np.zeros(16000)))
    assert r.status_code == 400 and "no speech" in r.json()["detail"]
    assert engine.calls == []


def test_an_api_key_protects_transcription_but_not_health(engine, monkeypatch):
    monkeypatch.setenv("ASR_API_KEY", "k-asr")
    with client_for(engine) as c:
        _check_key_protection(c)


def _check_key_protection(c):
    assert c.get("/health").status_code == 200
    assert post(c).status_code == 401
    wav = make_wav()
    ok = c.post("/transcribe", data={"lang": "hi"}, files={"audio": ("a.wav", wav, "audio/wav")},
                headers={"Authorization": "Bearer k-asr"})
    assert ok.status_code == 200
    bad = c.post("/transcribe", data={"lang": "hi"}, files={"audio": ("a.wav", wav, "audio/wav")},
                 headers={"Authorization": "Bearer wrong"})
    assert bad.status_code == 401
