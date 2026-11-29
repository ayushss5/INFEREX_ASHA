"""Bolo ASHA text-to-speech sidecar: AI4Bharat Indic-TTS (FastPitch + HiFi-GAN) behind a small HTTP API.

Runs natively on the host (not in the demo Docker image):  scripts/run-tts.sh  (127.0.0.1:8766)

GET  /health      -> {"ok", "model", "languages", "loaded", "detail", "device", "sample_rate"}   (always 200)
POST /synthesize  JSON {"text": str, "lang": "hi"|"bn"|"en"}
                  -> 200 audio/wav (mono 16-bit PCM), headers X-Audio-Seconds, X-Synthesis-Seconds
                     422 language not supported (only that: the backend reads 422 as "language")
                     400 empty text, text over 1000 characters, nothing speakable, or a malformed body
                     503 model not loaded yet or failed to load (detail says why) · 500 synthesis failed

The voices load once, in a background thread at startup, so /health answers while the first run downloads them.
Text is never logged or echoed: a request's log line has only language, character count, audio and synthesis time.
"""

import asyncio
import logging
import os
import secrets
import threading
import time
import traceback
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .audio import join_sentences, to_wav
from .languages import (DEFAULT_VOICE, OUTPUT_GAIN_DB, VOICES, UnsupportedLanguage, check_language, parse_languages,
                        parse_voices)
from .model import DEFAULT_SEED, DEVICES, MODEL_NAME, describe_load_error, load_engine
from .text import NothingToSpeak, prepare

log = logging.getLogger("tts")
LOADING = "voices are loading (the first run downloads about 1.5 GB per language)"
MAX_CHARS = 1000


class SynthesizeRequest(BaseModel):
    text: str
    lang: str


@dataclass
class ModelState:
    engine: object | None = None
    failed: bool = False
    detail: str | None = LOADING


def _settings() -> dict:
    """TTS_* settings, validated at startup so a typo stops the sidecar instead of failing every request."""
    device = os.environ.get("TTS_DEVICE", "auto")
    if device not in DEVICES:
        raise ValueError(f"TTS_DEVICE must be one of {', '.join(DEVICES)}")
    voice = os.environ.get("TTS_VOICE", DEFAULT_VOICE)
    if voice not in VOICES:
        raise ValueError(f"TTS_VOICE must be one of {', '.join(VOICES)}")
    threads = os.environ.get("TTS_THREADS")
    return {"languages": parse_languages(os.environ.get("TTS_LANGUAGES")), "device": device, "voice": voice,
            "voices": parse_voices(os.environ.get("TTS_VOICES")),
            "seed": int(os.environ.get("TTS_SEED", DEFAULT_SEED)), "threads": int(threads) if threads else None}


def default_loader(languages: tuple[str, ...]):
    s = _settings()
    return load_engine(languages, device=s["device"], voice=s["voice"], seed=s["seed"], threads=s["threads"],
                       voices=s["voices"])


def _redacted_traceback(exc: BaseException) -> str:
    text = "".join(traceback.format_exception(exc))
    token = os.environ.get("HF_TOKEN")
    return text.replace(token, "***") if token else text


def _require_key(authorization: str | None, env: str) -> None:
    """When TTS_API_KEY is set (the service is reachable from another host), every request must carry it as a bearer
    token. /health stays open for monitoring; it never contains audio or text."""
    expected = os.environ.get(env)
    if not expected:
        return
    scheme, _, given = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(given.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="missing or wrong API key", headers={"WWW-Authenticate": "Bearer"})


def create_app(loader=default_loader, *, background: bool = True, languages: tuple[str, ...] | None = None) -> FastAPI:
    state = ModelState()
    lock = asyncio.Lock()
    enabled = languages if languages is not None else _settings()["languages"]

    def load() -> None:
        started = time.monotonic()
        try:
            engine = loader(enabled)
        except Exception as exc:
            state.failed, state.detail = True, describe_load_error(exc)
            log.error("voices failed to load: %s\n%s", state.detail, _redacted_traceback(exc))
            return
        state.engine, state.detail = engine, None
        log.info("voices %s loaded on %s in %.0f s", ",".join(enabled), getattr(engine, "device", "?"),
                 time.monotonic() - started)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        if background:
            threading.Thread(target=load, name="tts-model-load", daemon=True).start()
        else:
            load()
        yield

    app = FastAPI(title="Bolo ASHA text-to-speech (AI4Bharat Indic-TTS)", lifespan=lifespan)
    app.state.model = state

    @app.exception_handler(RequestValidationError)
    async def bad_request(request, exc):  # keep 422 meaning "unsupported language" for the backend
        return JSONResponse({"detail": 'send a JSON body: {"text": "<what to say>", "lang": "hi"|"bn"|"en"}'},
                            status_code=400)

    @app.get("/health")
    def health() -> dict:
        engine = state.engine
        return {"ok": not state.failed, "model": MODEL_NAME, "languages": list(enabled),
                "loaded": engine is not None, "detail": state.detail,
                "device": getattr(engine, "device", None), "sample_rate": getattr(engine, "sample_rate", None)}

    @app.post("/synthesize")
    async def synthesize(body: SynthesizeRequest, authorization: str | None = Header(None)) -> Response:
        _require_key(authorization, "TTS_API_KEY")
        lang, text = body.lang, body.text
        try:
            check_language(lang, enabled)
        except UnsupportedLanguage as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        if not text.strip():
            raise HTTPException(status_code=400, detail="text is empty")
        if len(text) > MAX_CHARS:
            raise HTTPException(status_code=400, detail=f"text is longer than {MAX_CHARS} characters")
        engine = state.engine
        if engine is None:
            raise HTTPException(status_code=503, detail=state.detail or LOADING)
        try:
            sentences = prepare(text, lang, engine.vocabulary(lang))
        except NothingToSpeak as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:  # never let an exception message (which could quote the text) reach a log
            log.error("text preparation failed (%s)", type(exc).__name__)
            raise HTTPException(status_code=500, detail=f"synthesis failed ({type(exc).__name__})")

        def run():
            pieces = [engine.synthesize(sentence, lang) for sentence in sentences]
            return join_sentences(pieces, engine.sample_rate) * 10 ** (OUTPUT_GAIN_DB.get(lang, 0.0) / 20)

        async with lock:  # one synthesis at a time through the model
            started = time.monotonic()
            try:
                samples = await run_in_threadpool(run)
                if not len(samples):
                    raise RuntimeError("the model returned no audio")
            except Exception as exc:
                log.error("synthesis failed (%s)", type(exc).__name__)
                raise HTTPException(status_code=500, detail=f"synthesis failed ({type(exc).__name__})")
            elapsed = time.monotonic() - started
        seconds = len(samples) / engine.sample_rate
        log.info("synthesized %s: %d chars -> %.2f s of audio in %.2f s", lang, len(text), seconds, elapsed)
        return Response(to_wav(samples, engine.sample_rate), media_type="audio/wav",
                        headers={"X-Audio-Seconds": f"{seconds:.3f}", "X-Synthesis-Seconds": f"{elapsed:.3f}"})

    return app


app = create_app()
