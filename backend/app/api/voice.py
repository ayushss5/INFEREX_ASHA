"""Stateless voice API: the client sends the visit and what it was expecting; the server returns the next step."""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.engine.patch import PatchError, apply_patch
from app.engine.planner import plan_next
from app.engine.validate import validate_visit
from app.lang.normalize import normalize
from app.lang.packs import list_demo_languages, load_pack, load_registry
from app.providers.base import NoClip, ProviderError
from app.providers.stt_indicconformer import InvalidAudio, UnsupportedLanguage
from app.providers.tts_prerecorded import speech_key
from app.schemas import ENTRY_FIELDS, REQUIRED, Next, PatchOp, Visit

router = APIRouter(prefix="/api")
log = logging.getLogger("bolo.voice")
inference_log = logging.getLogger("bolo.inference")
SOURCE_FOR_INTENT = {"answer": "clarified", "correct": "corrected", "dont_know": "picker"}
STT_UNAVAILABLE = "live speech recognition is unavailable right now; type the visit or pick a demo clip"
STT_NO_LANGUAGE = "live speech recognition does not support this language"
MAX_AUDIO_BYTES = 2 * 1024 * 1024  # the browser sends at most 30 s of 16 kHz mono PCM16 (~0.96 MB)


class StartBody(BaseModel):
    lang: str
    worker_id: str
    transcript: str | None = None
    clip_id: str | None = None


class TurnBody(StartBody):
    worker_id: str = ""
    visit: Visit
    expecting: dict
    picker_value: str | int | None = None
    dont_know: bool = False


def _providers(request: Request):
    return request.app.state.providers


def _pack(lang: str):
    if lang not in list_demo_languages():
        raise HTTPException(status_code=422, detail="language not available")
    return load_pack(lang)


async def _up(provider) -> bool:
    return provider is not None and (not hasattr(provider, "available") or await provider.available())


def _stt_languages(stt) -> list[str]:
    """Languages the live STT takes; a provider that doesn't say is assumed to cover every demo language."""
    langs = getattr(stt, "supported_languages", None)
    available = list_demo_languages()
    return list(available) if langs is None else [code for code in langs if code in available]


def _utterance(request: Request, body: StartBody, pack) -> tuple[str, str]:
    if body.clip_id:
        try:
            return _providers(request).scripted_stt.transcript_for(body.clip_id, body.lang), "scripted"
        except NoClip:
            raise HTTPException(status_code=422, detail="unknown demo clip")
    text = (body.transcript or "").strip()
    if not normalize(text, pack):
        raise HTTPException(status_code=422, detail="empty transcript")
    return text, "typed"


def _with_audio(request: Request, nxt: Next, lang: str) -> Next:
    if nxt.text:
        key = speech_key(nxt.text, lang)
        _providers(request).remember_speech(key, nxt.text, lang)
        nxt.audio_url = f"/api/speak/{lang}/{key}"
    return nxt


@router.post("/visit/start")
async def start_visit(body: StartBody, request: Request) -> dict:
    pack = _pack(body.lang)
    text, source = _utterance(request, body, pack)
    visit, rec = await _providers(request).call_extraction("extract", text, pack, body.worker_id)
    visit.worker_id, visit.language, visit.transcript = body.worker_id, body.lang, [text]
    visit = validate_visit(visit, pack)
    nxt = _with_audio(request, plan_next(visit, pack, None, None), body.lang)
    log.info("visit %s started (%s, %s)", visit.id, source, rec.provider_label)
    return {"visit": visit, "next": nxt, "transcript": text, "source": source, "inference": _finish(rec, visit, body.lang),
            "provider": {"extraction": rec.provider_label, "fell_back": rec.fallback}}


def _field_counts(visit: Visit) -> dict:
    """Outcome of the application's own validation: required fields plus any field that holds a value."""
    counts = {"confirmed": 0, "needs_check": 0, "missing": 0}
    fields = [visit.village, visit.households_visited]
    for e in visit.entries:
        fields += [getattr(e, f) for f in REQUIRED[e.type]]
        fields += [getattr(e, f) for f in ENTRY_FIELDS if f not in REQUIRED[e.type] and getattr(e, f).value is not None]
    for f in fields:
        counts[f.status] += 1
    return counts


def _finish(rec, visit: Visit, lang: str) -> dict:
    rec.lang, rec.fields = lang, _field_counts(visit)
    inference_log.info("inference %s", json.dumps(rec.as_dict()))   # ids, engine and counts only: never patient text
    return rec.as_dict()


def _check_expecting(expecting: dict) -> None:
    kind = expecting.get("kind")
    if kind not in {"answer", "confirm", "correction"} or (kind == "answer" and not expecting.get("path")):
        raise HTTPException(status_code=422, detail="expecting must be answer (with path), confirm or correction")


@router.post("/visit/turn")
async def visit_turn(body: TurnBody, request: Request) -> dict:
    pack = _pack(body.lang)
    _check_expecting(body.expecting)
    if body.visit.confirmed_at is not None:
        raise HTTPException(status_code=409, detail="visit already confirmed")
    now = datetime.now(timezone.utc)
    visit = body.visit.model_copy(deep=True)
    provider, fell_back, text, source, rec = "picker", False, None, "picker", None
    if body.expecting.get("kind") == "answer" and (body.picker_value is not None or body.dont_know):
        intent = "dont_know" if body.dont_know else "answer"
        ops = [PatchOp(op="set", path=body.expecting["path"], value=None if body.dont_know else body.picker_value)]
        source_for_patch = "picker"
    else:
        text, source = _utterance(request, body, pack)
        visit.transcript.append(text)
        result, rec = await _providers(request).call_extraction("interpret", visit, text, body.expecting, pack)
        intent, ops = result.intent, result.ops
        provider, fell_back = rec.provider_label, rec.fallback
        source_for_patch = SOURCE_FOR_INTENT.get(intent, "corrected")
    try:
        if ops:
            visit = apply_patch(visit, ops, source_for_patch, now)
    except PatchError:
        intent = "unclear"
    visit = validate_visit(visit, pack)
    nxt = _with_audio(request, plan_next(visit, pack, body.expecting, intent), body.lang)
    log.info("visit %s turn intent=%s (%s, %s)", visit.id, intent, source, provider)
    return {"visit": visit, "intent": intent, "next": nxt, "transcript": text, "source": source,
            "inference": _finish(rec, visit, body.lang) if rec else None,
            "provider": {"extraction": provider, "fell_back": fell_back}}


@router.post("/transcribe")
async def transcribe(request: Request, lang: str = Form(...), audio: UploadFile = File(...)) -> dict:
    _pack(lang)
    stt = _providers(request).stt_live
    try:
        if not await _up(stt):
            raise HTTPException(status_code=503, detail=STT_UNAVAILABLE)
        if lang not in _stt_languages(stt):
            raise HTTPException(status_code=422, detail=STT_NO_LANGUAGE)
        wav = await audio.read(MAX_AUDIO_BYTES + 1)
        if len(wav) > MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="recording is too long")
        try:
            text = await stt.transcribe(wav, lang)
        except UnsupportedLanguage:
            raise HTTPException(status_code=422, detail=STT_NO_LANGUAGE)
        except InvalidAudio:
            raise HTTPException(status_code=422, detail="the recording could not be used; please record again")
        except ProviderError as exc:  # sidecar down, model not loaded, timeout: the client falls back to typing / clips
            log.warning("live speech recognition failed (%s)", type(exc).__name__)
            raise HTTPException(status_code=503, detail=STT_UNAVAILABLE)
        return {"transcript": text, "provider": stt.name}
    finally:
        await audio.close()  # audio is processed in memory and never kept


@router.get("/speak/{lang}/{key}")
async def speak(lang: str, key: str, request: Request):
    providers = _providers(request)
    path = providers.prerecorded.clip_path(key, lang)
    if path:
        return FileResponse(path, media_type="audio/mpeg")
    remembered = providers.recent_speech.get(key)
    if providers.tts_live is not None and remembered:
        audio = await providers.tts_live.speak(*remembered)
        if audio:
            return Response(audio, media_type="audio/wav")
    raise HTTPException(status_code=404)


@router.get("/capabilities")
async def capabilities(request: Request) -> dict:
    p = _providers(request)

    async def cap(live, fallback):
        return {"provider": live.name, "live": True} if await _up(live) else {"provider": fallback, "live": False}

    stt, ext, tts = await cap(p.stt_live, "scripted"), await cap(p.extraction_live, "rules"), await cap(p.tts_live, "prerecorded")
    stt["languages"] = _stt_languages(p.stt_live) if stt["live"] else []  # the frontend shows the mic only for these
    lives = [c["live"] for c in (stt, ext, tts)]
    available = set(list_demo_languages())
    return {
        "mode": "live" if all(lives) else "mixed" if any(lives) else "demo",
        "stt": stt, "extraction": ext, "tts": tts,
        "external_audio": any(getattr(x, "external", False) for x in (p.stt_live, p.tts_live) if x),
        "storage": request.app.state.storage.as_dict(),
        "languages": [{"code": l.code, "name_native": l.name_native, "name_en": l.name_en, "dir": l.dir,
                       "status": "available" if l.code in available else "planned"} for l in load_registry()],
    }


@router.get("/health/extraction")
async def extraction_health(request: Request) -> dict:
    """Is live Gemma extraction usable right now, and if not, why. The browser never talks to Ollama directly."""
    live = _providers(request).extraction_live
    if live is None:
        return {"provider": "rules", "enabled": False, "live": False,
                "detail": "Gemma is off (GEMMA_ENABLED=false or EXTRACTION_PROVIDER=rules): rule-based extraction"}
    return await live.status()


@router.get("/languages/{code}")
def language(code: str) -> dict:
    pack = _pack(code)
    return {"code": pack.code, "dir": pack.dir, "fonts": pack.fonts, "verified": pack.verified,
            "ui": pack.ui, "prompts": pack.prompts, "choices": pack.lexicon.choices}


@router.get("/demo/{lang}/scenario")
def scenario(lang: str, request: Request) -> dict:
    pack = _pack(lang)
    audio_dir = Path(request.app.state.settings.demo_dir) / "audio" / lang
    steps = [{"id": s.id, "transcript": s.transcript,
              "audio_url": f"/demo-audio/{lang}/{s.audio}" if s.audio and (audio_dir / s.audio).is_file() else None}
             for s in pack.scenario.steps]
    return {"synthetic": True, "steps": steps, "replies": pack.scenario.replies}
