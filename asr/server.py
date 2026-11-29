"""Bolo ASHA speech-recognition sidecar: route English to Whisper and Indic languages to IndicConformer.

Runs natively on the host (not in the demo Docker image):  uvicorn asr.server:app --port 8765 --env-file .env

GET  /health      -> {"ok", "model", "languages", "loaded", "detail", "device"}   (always 200)
POST /transcribe  multipart: audio=<WAV>, lang=<hi|bn|ta|en>, decoder=<ctc|rnnt> (optional)
                  -> 200 {"text", "lang", "seconds"}  (seconds = duration of the audio received)
                     422 language or decoder not supported (only these: the backend reads 422 as "language")
                     400 bad request or unusable audio · 413 audio over 2 MB · 503 model not loaded · 500 model failure

The model loads once, in a background thread at startup, so /health answers while the first run downloads it.
Transcripts and audio are never logged: only duration, language, decoder and timing.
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

from fastapi import FastAPI, File, Form, Header, HTTPException, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .audio import MAX_BYTES, AudioError, prepare
from .english import MODEL as ENGLISH_MODEL, PROVIDER as ENGLISH_PROVIDER, load_english
from .languages import SUPPORTED, UnsupportedLanguage, to_model_code
from .model import DECODERS, MODEL_ID, MODEL_REVISION, describe_load_error, load_engine

log = logging.getLogger("asr")
LOADING = "model is loading (the first run downloads about 2.4 GB)"


@dataclass
class ModelState:
    engine: object | None = None
    failed: bool = False
    detail: str | None = LOADING


def default_loader():
    return load_engine(os.environ.get("HF_TOKEN") or None, os.environ.get("ASR_MODEL_REVISION") or MODEL_REVISION)


def _redacted_traceback(exc: BaseException) -> str:
    text = "".join(traceback.format_exception(exc))
    token = os.environ.get("HF_TOKEN")
    return text.replace(token, "***") if token else text


def _require_key(authorization: str | None, env: str) -> None:
    """When ASR_API_KEY is set (the service is reachable from another host), every request must carry it as a bearer
    token. /health stays open for monitoring; it never contains audio or text."""
    expected = os.environ.get(env)
    if not expected:
        return
    scheme, _, given = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(given.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="missing or wrong API key", headers={"WWW-Authenticate": "Bearer"})


def create_app(loader=default_loader, *, english_loader=None, background: bool = True) -> FastAPI:
    state = ModelState()
    english = ModelState(detail="English speech model is loading") if english_loader else None
    lock = asyncio.Lock()
    default_decoder = os.environ.get("ASR_DECODER", "ctc")
    revision = os.environ.get("ASR_MODEL_REVISION") or MODEL_REVISION
    if default_decoder not in DECODERS:
        raise ValueError(f"ASR_DECODER must be one of {', '.join(DECODERS)}")

    def load() -> None:
        started = time.monotonic()
        try:
            engine = loader()
        except Exception as exc:
            state.failed, state.detail = True, describe_load_error(exc, token_set=bool(os.environ.get("HF_TOKEN")))
            log.error("model failed to load: %s\n%s", state.detail, _redacted_traceback(exc))
            return
        state.engine, state.detail = engine, None
        log.info("model loaded on %s in %.0f s", getattr(engine, "device", "?"), time.monotonic() - started)

    def load_models() -> None:
        load()
        if english is None:
            return
        try:
            english.engine = english_loader()
        except Exception as exc:
            english.failed = True
            english.detail = "English speech model is unavailable. Check the offline English setup in asr/README.md."
            log.error("English speech model failed to load (%s)", type(exc).__name__)
        else:
            english.detail = None
            log.info("English speech model loaded: %s", ENGLISH_MODEL)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        if background:
            threading.Thread(target=load_models, name="asr-model-load", daemon=True).start()
        else:
            load_models()
        yield

    app = FastAPI(title="Bolo ASHA speech recognition (IndicConformer)", lifespan=lifespan)
    app.state.model = state

    @app.exception_handler(RequestValidationError)
    async def bad_request(request, exc):  # keep 422 meaning "unsupported language" for the backend
        return JSONResponse({"detail": "send multipart form fields: audio (a WAV file) and lang"}, status_code=400)

    @app.get("/health")
    def health() -> dict:
        status = {"ok": not state.failed, "model": MODEL_ID, "languages": list(SUPPORTED),
                "loaded": state.engine is not None, "detail": state.detail,
                  "device": getattr(state.engine, "device", None), "revision": revision, "decoder": default_decoder}
        if english is not None:
            ready = english.engine is not None
            status["english"] = {"loaded": ready, "provider": ENGLISH_PROVIDER, "model": ENGLISH_MODEL,
                                 "detail": english.detail}
            status["languages"] = (list(SUPPORTED) if state.engine is not None else []) + (["en"] if ready else [])
            if ready:
                status.update(ok=True, loaded=True, detail=None)
            elif state.failed and not english.failed:
                status.update(ok=True, detail=english.detail)
        return status

    @app.post("/transcribe")
    async def transcribe(response: Response, audio: UploadFile = File(...), lang: str = Form(...), decoder: str | None = Form(None),
                         authorization: str | None = Header(None)) -> dict:
        _require_key(authorization, "ASR_API_KEY")
        try:
            if lang == "en" and english is not None:
                model_state, model_lang, decoder = english, "en", ENGLISH_PROVIDER
            else:
                model_state = state
                try:
                    model_lang = to_model_code(lang)
                except UnsupportedLanguage as exc:
                    raise HTTPException(status_code=422, detail=str(exc))
                decoder = decoder or default_decoder
                if decoder not in DECODERS:
                    raise HTTPException(status_code=422, detail=f"decoder must be one of: {', '.join(DECODERS)}")
            engine = model_state.engine
            if engine is None:
                raise HTTPException(status_code=503, detail=model_state.detail or LOADING)
            preflight = time.perf_counter()
            try:
                samples, seconds = prepare(await audio.read(MAX_BYTES + 1))
            except AudioError as exc:
                raise HTTPException(status_code=exc.status, detail=str(exc))
            prepared = time.perf_counter()
            async with lock:  # one utterance at a time through the model
                started = time.perf_counter()
                try:
                    text = await run_in_threadpool(engine.transcribe, samples, model_lang, decoder)
                except Exception as exc:
                    log.error("transcription failed (%s)", type(exc).__name__)
                    raise HTTPException(status_code=500, detail=f"transcription failed ({type(exc).__name__})")
            elapsed = time.perf_counter() - started
            response.headers["Server-Timing"] = (
                f"prep;dur={(prepared - preflight) * 1000:.2f}, queue;dur={(started - prepared) * 1000:.2f}, "
                f"asr;dur={elapsed * 1000:.2f}"
            )
            log.info("transcribed %.1f s of %s audio (%s) in %.2f s", seconds, lang, decoder, elapsed)
            return {"text": text, "lang": lang, "seconds": round(seconds, 3)}
        finally:
            await audio.close()  # processed in memory; nothing is kept

    return app


app = create_app(english_loader=load_english)
