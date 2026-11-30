"""Stateless voice API: the client sends the visit and what it was expecting; the server returns the next step."""

import json
import logging
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import text as sql

from app.engine.answers import destination_answer, duration_answer, referral_answer
from app.engine.confirm import nothing_to_change, readback_reply
from app.engine.identity import (entry_for_path, looks_like_name, name_answer, name_correction, relative_answer,
                                 self_answer, spelling_candidate)
from app.engine.illness import ILLNESS_FIELD, illness_answer, needs_illness_answer
from app.engine.patch import PatchError, apply_patch
from app.engine.planner import identity_recovery, plan_next, spelling_check
from app.engine.turn import (explicit_age_answer, explicit_age_correction, explicit_duration_answer,
                             explicit_duration_correction, explicit_numeric_correction)
from app.engine.validate import relation_codes, required_fields, validate_visit
from app.lang.normalize import contains, normalize
from app.lang.packs import list_demo_languages, load_pack, load_registry
from app.lang.yesno import classify_short
from app.providers.base import NoClip, ProviderError
from app.providers.stt_indicconformer import InvalidAudio, TranscriptionFailed, UnsupportedLanguage
from app.providers.tts_prerecorded import speech_key
from app.schemas import ENTRY_FIELDS, NUMERIC_FIELDS, REQUIRED, SELF, Field as VisitField, Next, PatchOp, UtteranceSource, Visit

router = APIRouter(prefix="/api")
log = logging.getLogger("bolo.voice")
inference_log = logging.getLogger("bolo.inference")
SOURCE_FOR_INTENT = {"answer": "clarified", "correct": "corrected", "dont_know": "picker"}
STT_UNAVAILABLE = "live speech recognition is unavailable right now; type the visit or try again"
STT_NO_LANGUAGE = "live speech recognition does not support this language"
SPEECH_UNAVAILABLE = "speech output is unavailable right now; read the text on screen"
MAX_AUDIO_BYTES = 2 * 1024 * 1024  # the browser sends at most 30 s of 16 kHz mono PCM16 (~0.96 MB)
# A recurring English homophone in the fictional speech audit. Ask for review without guessing what was spoken.
SPEECH_REVIEW = {"en": re.compile(r"\b(?:no|has|have|had)\s+(?:a\s+)?favou?r\b", re.IGNORECASE)}
# while one of these is asked, a name in the reply answers that question; it is not a correction of a name
IDENTITY_FIELDS = {"person_name", "relation", "patient_name"}


class StartBody(BaseModel):
    lang: str
    worker_id: str
    transcript: str | None = None
    clip_id: str | None = None
    source: UtteranceSource | None = None  # how the transcript was given; older clients send none ("typed")
    demo: bool = False                     # the worker chose demo mode: everything recorded is demo data
    cloud_consent: StrictBool = False      # explicit per-request opt-in for fictional text


class TurnBody(StartBody):
    worker_id: str = ""
    visit: Visit
    expecting: dict
    picker_value: str | int | None = None
    dont_know: bool = False
    patient_name: str | None = Field(None, min_length=1, max_length=60)


class SpeechBody(BaseModel):
    lang: str
    text: str = Field(min_length=1, max_length=1000)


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
        if not body.demo:
            raise HTTPException(status_code=422, detail="demo clips require explicit demo mode")
        try:
            return _providers(request).scripted_stt.transcript_for(body.clip_id, body.lang), "scripted"
        except NoClip:
            raise HTTPException(status_code=422, detail="unknown demo clip")
    text = (body.transcript or "").strip()
    if not normalize(text, pack):
        raise HTTPException(status_code=422, detail="empty transcript")
    return text, body.source if body.source in ("live", "typed", "picker") else "typed"


def _add_utterance(visit: Visit, text: str, source: str) -> None:
    sources = visit.transcript_sources + [None] * (len(visit.transcript) - len(visit.transcript_sources))
    visit.transcript.append(text)
    visit.transcript_sources = sources[: len(visit.transcript) - 1] + [source]


async def _with_audio(request: Request, nxt: Next, lang: str, *, demo: bool) -> Next:
    """Prepare live synthesis or attach a prerecorded prompt for an explicit demo."""
    if nxt.text:
        nxt.audio_url = await _prepare_speech(request, nxt.text, lang, demo=demo)
    return nxt


async def _prepare_speech(request: Request, text: str, lang: str, *, demo: bool = False) -> str | None:
    p = _providers(request)
    key = speech_key(text, lang)
    if demo and p.prerecorded.clip_path(key, lang):
        return f"/api/speak/{lang}/{key}?demo=1"
    if not await p.can_speak(lang):
        return None
    # A stable key is safe for the shared opening prompt. Each personalized prompt gets its own replay URL.
    if not demo and text != _pack(lang).prompts["press_to_speak"]:
        key = secrets.token_hex(16)
    p.remember_speech(key, text, lang)
    p.prefetch_speech(key)
    return f"/api/speak/{lang}/{key}"


def _signed(request: Request, nxt: Next, visit: Visit) -> Next:
    """A read-back carries the server's token for exactly the fields read back; the yes must bring it back."""
    if nxt.kind == "readback":
        nxt.readback_token = request.app.state.confirmations.readback_token(visit)
    return nxt


@router.post("/visit/start")
async def start_visit(body: StartBody, request: Request) -> dict:
    pack = _pack(body.lang)
    text, source = _utterance(request, body, pack)
    visit, rec = await _providers(request).call_extraction(
        "extract", text, pack, body.worker_id, demo=body.demo,
        cloud_consent=body.cloud_consent and source != "scripted",
    )
    visit.worker_id, visit.language, visit.transcript, visit.transcript_sources = body.worker_id, body.lang, [text], [source]
    visit.is_synthetic = body.demo or source == "scripted"   # real typed or spoken visits are real data
    visit = validate_visit(visit, pack)
    nxt = plan_next(visit, pack, None, None)
    nxt = _signed(request, await _with_audio(request, nxt, body.lang, demo=visit.is_synthetic), visit)
    log.info("visit %s started (%s, %s)", visit.id, source, rec.provider_label)
    return {"visit": visit, "next": nxt, "transcript": text, "source": source, "inference": _finish(rec, visit, body.lang),
            "provider": {"extraction": rec.provider_label, "fell_back": rec.fallback}}


def _field_counts(visit: Visit) -> dict:
    """Outcome of the application's own validation: required fields plus any field that holds a value."""
    counts = {"confirmed": 0, "needs_check": 0, "missing": 0}
    fields = [visit.village, visit.households_visited]
    if needs_illness_answer(visit):
        fields.append(visit.illness_reported or VisitField())
    for e in visit.entries:
        required = required_fields(e)
        fields += [getattr(e, f) for f in required]
        fields += [getattr(e, f) for f in ENTRY_FIELDS if f not in required and getattr(e, f).value is not None]
    for f in fields:
        counts[f.status] += 1
    return counts


def _finish(rec, visit: Visit, lang: str) -> dict:
    rec.lang, rec.fields = lang, _field_counts(visit)
    inference_log.info("inference %s", json.dumps(rec.as_dict()))   # ids, engine and counts only: never patient text
    return rec.as_dict()


def _settled_intent(intent: str, ops: list, text: str, expecting: dict, pack) -> str:
    """Only a plain yes, recognised by the local yes/no classifier while a read-back is open, confirms a visit.

    A model's "confirm" never authorises a save: with field changes it is a correction (the record is read back
    again), without them the app asks for a plain yes or no again."""
    if intent != "confirm":
        return intent
    if not ops and expecting.get("kind") == "confirm" and classify_short(text, pack) == "yes":
        return "confirm"
    return "correct" if ops else "unclear"


def _check_expecting(expecting: dict, visit: Visit) -> None:
    kind = expecting.get("kind")
    path = expecting.get("path")
    attempt = expecting.get("attempt", 0)
    if (not isinstance(kind, str) or kind not in {"answer", "identity", "confirm", "correction"}
            or type(attempt) is not int or attempt < 0):
        raise HTTPException(status_code=422, detail="invalid conversation step")
    if kind not in {"answer", "identity"}:
        return
    parts = path.split("/") if isinstance(path, str) else []
    if kind == "answer" and (path == ILLNESS_FIELD or path in REQUIRED["visit"]):
        return
    if (len(parts) == 3 and parts[0] == "entries" and parts[2] in ENTRY_FIELDS
            and any(entry.id == parts[1] for entry in visit.entries)):
        return
    raise HTTPException(status_code=422, detail="invalid conversation step")


def _named_patient(path: str, name: str) -> list[PatchOp]:
    person_path = path.rsplit("/", 1)[0] + "/person_name"
    return [PatchOp(op="set", path=person_path, value=name, evidence=name),
            PatchOp(op="set", path=path, value=SELF, evidence=name)]


def _current_value(visit: Visit, path: str):
    parts = path.split("/")
    if len(parts) == 1 and parts[0] in REQUIRED["visit"]:
        return getattr(visit, parts[0]).value
    entry = next((e for e in visit.entries if len(parts) == 3 and e.id == parts[1] and parts[2] in ENTRY_FIELDS), None)
    return getattr(entry, parts[2]).value if entry else None


def _restated(visit: Visit, op: PatchOp, text: str, pack) -> bool:
    """A model op that only repeats a field's current value, quoting words that are not in this reply. It changes
    nothing, so it is dropped instead of making the reply's real, quoted change look ungrounded."""
    if op.op != "set" or op.value is None or (op.evidence and contains(text, op.evidence, pack)):
        return False
    current = _current_value(visit, op.path)
    return current is not None and normalize(str(current), pack) == normalize(str(op.value), pack)


def _model_ops_grounded(visit: Visit, ops: list[PatchOp], text: str, expecting: dict, pack) -> bool:
    """Require this reply's evidence and disambiguate affected people before applying any model patch."""
    focused = expecting.get("path", "").split("/") if expecting.get("kind") == "answer" else []
    entries = {entry.id: entry for entry in visit.entries}
    keywords = {normalize(k, pack): f for k, f in pack.lexicon.field_keywords.items()}
    named = {keywords[t] for t in normalize(text, pack).split() if t in keywords} & NUMERIC_FIELDS   # "घर" → houses
    for op in ops:
        if op.op != "set" or not op.evidence or not contains(text, op.evidence, pack):
            return False
        field = op.path.split("/")[-1]
        if field in NUMERIC_FIELDS and named and field not in named:   # her number is of something else
            return False
        if op.value is None and not any(contains(text, phrase, pack) for phrase in pack.lexicon.dont_know):
            return False
        parts = op.path.split("/")
        if len(parts) != 3 or len(entries) < 2 or parts[:2] == focused[:2]:
            continue
        target = entries.get(parts[1])
        if target:
            field = parts[2]
            competitors = [entry for entry in entries.values() if entry.id != target.id and
                           (field in REQUIRED[entry.type] or field in ENTRY_FIELDS and getattr(entry, field).value is not None)]
            if not competitors:
                continue
        if not target or target.person_name.status != "confirmed" or not contains(text, str(target.person_name.value), pack):
            return False
        same_name = [entry for entry in entries.values() if contains(str(entry.person_name.value), str(target.person_name.value), pack)]
        if len(same_name) > 1 and (
            target.relation.status != "confirmed" or relation_codes(text, pack) != {target.relation.value}
            or sum(entry.relation.value == target.relation.value for entry in same_name) != 1
        ):
            return False
    return True


@router.post("/visit/turn")
async def visit_turn(body: TurnBody, request: Request) -> dict:
    pack = _pack(body.lang)
    _check_expecting(body.expecting, body.visit)
    if body.visit.confirmed_at is not None:
        raise HTTPException(status_code=409, detail="visit already confirmed")
    if body.demo and not body.visit.is_synthetic:
        raise HTTPException(status_code=422, detail="a live visit cannot switch to demo mode")
    now = datetime.now(timezone.utc)
    visit = body.visit.model_copy(deep=True)
    expected = body.expecting["kind"]
    path = body.expecting.get("path") if expected in {"answer", "identity"} else ""
    entry = entry_for_path(visit, path)
    relation_path = f"entries/{entry.id}/relation" if entry else None
    focus = path == relation_path and entry is not None
    next_override = None
    provider, fell_back, text, source, rec = "picker", False, None, "picker", None
    if path == ILLNESS_FIELD and expected == "answer" and body.patient_name is None:
        if body.dont_know or body.picker_value is not None:
            text = pack.lexicon.dont_know[0] if body.dont_know else str(body.picker_value)
        else:
            text, source = _utterance(request, body, pack)
        _add_utterance(visit, text, source)
        answer = illness_answer(text, pack)
        provider = "deterministic-illness"
        intent = "dont_know" if answer == "dont_know" else "answer" if answer else "unclear"
        source_for_patch = SOURCE_FOR_INTENT.get(intent, "clarified")
        ops = [PatchOp(op="set", path=path, value=None if answer == "dont_know" else answer, evidence=text)] if answer else []
        if answer == "yes" and needs_illness_answer(visit):
            ops.append(PatchOp(op="add_entry", path="entries", value={"type": "sick_referral"}))
    elif body.patient_name is not None:
        if expected != "answer" or not focus or body.picker_value is not None or body.dont_know:
            raise HTTPException(status_code=422, detail="patient name entry requires an open identity question")
        text = body.patient_name.strip()
        if not looks_like_name(text):
            raise HTTPException(status_code=422, detail="enter the patient's name")
        _add_utterance(visit, text, source)
        intent, ops, source_for_patch = "answer", _named_patient(path, text), "picker"
    elif expected == "answer" and (body.picker_value is not None or body.dont_know):
        intent = "dont_know" if body.dont_know else "answer"
        value = None if body.dont_know else body.picker_value
        if isinstance(value, str) and body.expecting["path"].endswith("/duration_days"):
            value = duration_answer(value, pack)   # typed "2 months" keeps its unit; "a few days" is not a duration
            intent = "answer" if value is not None else "unclear"
        ops = [PatchOp(op="set", path=body.expecting["path"], value=value)] if intent != "unclear" else []
        source_for_patch = "picker"
    else:
        text, source = _utterance(request, body, pack)
        _add_utterance(visit, text, source)
        if body.demo or source == "scripted":
            visit.is_synthetic = True                          # once demo, always demo
        if expected == "identity":
            candidate = (spelling_candidate(visit, entry, visit.transcript[-2], pack)
                         if focus and len(visit.transcript) > 2 else None)
            if not candidate or candidate != body.expecting.get("candidate"):
                raise HTTPException(status_code=422, detail="no matching spelling to confirm")
            provider = "deterministic-identity"
            if classify_short(text, pack) == "yes":
                intent, ops = "answer", _named_patient(path, candidate)
            else:
                intent, ops = "unclear", []
                next_override = identity_recovery(visit, pack, path)
        elif focus and entry.person_name.status == "confirmed" and self_answer(visit, entry, text, pack):
            provider, intent = "deterministic-identity", "answer"
            ops = [PatchOp(op="set", path=path, value=SELF, evidence=text)]
        elif (entry and entry.person_name.status == "confirmed" and entry.relation.value in (None, SELF)
              and (candidate := spelling_candidate(visit, entry, text, pack))):
            provider, intent, ops = "deterministic-identity", "unclear", []
            next_override = spelling_check(visit, pack, relation_path, candidate)
        # the answer to "what is the patient's name?": "Rahul." is Rahul himself, "My mother Sita." is her mother
        elif (expected == "answer" and entry and path == f"entries/{entry.id}/person_name"
              and (ops := name_answer(visit, entry, text, pack))):
            provider, intent = "deterministic-identity", "answer"
        # the answer to "is Ramesh ji the one who is unwell?" that names the relative: "His son Amit."
        elif focus and entry.person_name.status == "confirmed" and (ops := relative_answer(visit, entry, text, pack)):
            provider, intent = "deterministic-identity", "answer"
        # "Sorry, I meant Rohit." / "Not Priya, Pooja.": the same patient, renamed; nothing else changes
        elif ((expected in {"confirm", "correction"} or (expected == "answer" and path.split("/")[-1] not in IDENTITY_FIELDS))
              and (ops := name_correction(visit, text, pack))):
            provider, intent = "deterministic-correction", "correct"
        elif expected in {"confirm", "correction"} and (op := explicit_age_correction(visit, text, pack)):
            provider, intent, ops = "deterministic-correction", "correct", [op]
        # one number corrected at the read-back ("नहीं, घर नौ थे"): its field and value are in her words, so Gemma is
        # not asked to choose (it sometimes wrote the houses into the patient's "count")
        # how long she has been ill, changed at the read-back ("No, it has been two months.", "नहीं, दो साल से"):
        # before the number corrections, which would read "साल" as an age
        elif expected in {"confirm", "correction"} and (op := explicit_duration_correction(visit, text, pack)):
            provider, intent, ops = "deterministic-correction", "correct", [op]
        elif expected in {"confirm", "correction"} and (op := explicit_numeric_correction(visit, text, pack)):
            provider, intent, ops = "deterministic-correction", "correct", [op]
        # the read-back answered as a whole: "Yes, it is correct." confirms, "হ্যাঁ, কিন্তু নামটা ভুল।" asks what to change,
        # "Maybe…" asks again. Gemma is not asked: it confirmed these, but also wrote "the name is wrong" into the name.
        # A plain yes / no / don't know keeps its own path; any reply with a value goes on to Gemma below.
        elif (expected == "confirm" and classify_short(text, pack) not in {"yes", "no", "dont_know"}
              and (reply := readback_reply(text, pack))):
            provider, intent, ops = "deterministic-yes-no", reply, []
        # after "What should I change?", "No, nothing." / "कुछ नहीं" / "Yes, everything is correct": there is no read-back
        # token at this step, so this "confirm" is refused below and the record is read back again for a fresh yes
        elif expected == "correction" and nothing_to_change(text, pack):
            provider, intent, ops = "deterministic-yes-no", "confirm", []
        elif expected == "answer" and not visit.is_synthetic and (op := explicit_age_answer(path, text, pack)):
            provider, intent, ops = "deterministic-age", "answer", [op]
        elif expected == "answer" and (op := explicit_duration_answer(path, text, pack)):
            provider, intent, ops = "deterministic-duration", "answer", [op]
        # referral is a fixed sequence the backend owns: did she refer them, and only after a yes, where
        elif entry and path.endswith("/referred") and (ops := referral_answer(entry, text, pack)):
            provider, intent = "deterministic-referral", "answer"
        elif entry and path.endswith("/referred_to") and (ops := destination_answer(entry, text, pack)):
            provider, intent = "deterministic-referral", "answer"
        else:
            result, rec = await _providers(request).call_extraction(
                "interpret", visit, text, body.expecting, pack, demo=visit.is_synthetic,
                cloud_consent=body.cloud_consent and source != "scripted",
            )
            intent, ops = _settled_intent(result.intent, result.ops, text, body.expecting, pack), result.ops
            provider, fell_back = rec.provider_label, rec.fallback
            if rec.engine in {"gemma", "ollama-model"}:
                changes = [op for op in ops if not _restated(visit, op, text, pack)]
                if (ops and not changes and intent in {"answer", "correct"}) or not _model_ops_grounded(
                        visit, changes, text, body.expecting, pack):
                    intent, ops = "unclear", []
                else:
                    ops = changes
        source_for_patch = SOURCE_FOR_INTENT.get(intent, "corrected")
    confirmations = request.app.state.confirmations
    planned = intent
    try:
        if ops:
            visit = apply_patch(visit, ops, source_for_patch, now)
    except PatchError:
        intent = planned = "unclear"
    visit = validate_visit(visit, pack)
    if intent == "confirm" and not confirmations.readback_ok(visit, body.expecting.get("readback")):
        # Validation can change an older draft. A yes only confirms the record that was read back.
        intent, planned = "unclear", None
    nxt = next_override or plan_next(visit, pack, body.expecting, planned)
    if nxt.kind == "ready_to_save":
        visit = confirmations.confirm(visit, now)
    nxt = _signed(request, await _with_audio(request, nxt, body.lang, demo=visit.is_synthetic), visit)
    log.info("visit %s turn intent=%s (%s, %s)", visit.id, intent, source, provider)
    return {"visit": visit, "intent": intent, "next": nxt, "transcript": text, "source": source,
            "inference": _finish(rec, visit, body.lang) if rec else None,
            "provider": {"extraction": provider, "fell_back": fell_back}}


@router.post("/transcribe")
async def transcribe(request: Request, response: Response, lang: str = Form(...), audio: UploadFile = File(...)) -> dict:
    _pack(lang)
    stt = _providers(request).stt_live
    try:
        if not await _up(stt):
            raise HTTPException(status_code=503, detail=STT_UNAVAILABLE)
        if lang not in _stt_languages(stt):
            if lang == "en" and getattr(stt, "english", None):
                raise HTTPException(status_code=503, detail=STT_UNAVAILABLE)
            raise HTTPException(status_code=422, detail=STT_NO_LANGUAGE)
        wav = await audio.read(MAX_AUDIO_BYTES + 1)
        if len(wav) > MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="recording is too long")
        sent = time.perf_counter()
        try:
            text = await stt.transcribe(wav, lang)
        except UnsupportedLanguage:
            raise HTTPException(status_code=422, detail=STT_NO_LANGUAGE)
        except InvalidAudio:
            raise HTTPException(status_code=422, detail="the recording could not be used; please record again")
        except TranscriptionFailed:
            log.warning("live speech recognition failed on one recording")
            raise HTTPException(status_code=502, detail="speech recognition failed on this recording; try again or type")
        except ProviderError as exc:  # sidecar down, model not loaded, timeout: the client falls back to typing / clips
            log.warning("live speech recognition failed (%s)", type(exc).__name__)
            raise HTTPException(status_code=503, detail=STT_UNAVAILABLE)
        received = time.perf_counter()
        if not text.strip():
            raise HTTPException(status_code=422, detail="no speech recognized; please record again")
        english = getattr(stt, "english", None) if lang == "en" else None
        result = {"transcript": text, "provider": (english or {}).get("provider") or stt.name}
        if (pattern := SPEECH_REVIEW.get(lang)) and (matches := list(dict.fromkeys(pattern.findall(text)))):
            result["review"] = matches
        response.headers["Server-Timing"] = (
            f"asr_proxy;dur={(received - sent) * 1000:.2f}, postprocess;dur={(time.perf_counter() - received) * 1000:.2f}"
        )
        return result
    finally:
        await audio.close()  # audio is processed in memory and never kept


@router.post("/speech/prepare")
async def prepare_speech(body: SpeechBody, request: Request) -> dict:
    pack = _pack(body.lang)
    if not normalize(body.text, pack):
        raise HTTPException(status_code=422, detail="empty speech text")
    return {"audio_url": await _prepare_speech(request, body.text, body.lang)}


@router.get("/speak/{lang}/{key}")
async def speak(lang: str, key: str, request: Request, demo: bool = False):
    providers = _providers(request)
    if demo:
        path = providers.prerecorded.clip_path(key, lang)
        if path:
            return FileResponse(path, media_type="audio/mpeg")
    remembered = providers.recent_speech.get(key)
    if providers.tts_live is None or remembered is None or remembered[1] != lang:
        raise HTTPException(status_code=404)
    try:
        audio = await providers.speech(key)
    except ProviderError as exc:  # the question stays on screen; the visit goes on
        log.warning("speech synthesis failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail=SPEECH_UNAVAILABLE)
    if audio is None:
        raise HTTPException(status_code=404)
    headers = {"cache-control": "no-store", "accept-ranges": "bytes"}
    requested = request.headers.get("range")
    if not requested:
        return Response(audio, media_type="audio/wav", headers=headers)
    # WebKit can probe audio with a two-byte request before fetching the WAV.
    match = re.fullmatch(r"bytes=([0-9]{0,19})-([0-9]{0,19})", requested)
    if match and (match[1] or match[2]):
        start = int(match[1]) if match[1] else max(0, len(audio) - int(match[2]))
        end = min(int(match[2]), len(audio) - 1) if match[1] and match[2] else len(audio) - 1
        if start <= end:
            headers["content-range"] = f"bytes {start}-{end}/{len(audio)}"
            return Response(audio[start:end + 1], 206, headers=headers, media_type="audio/wav")
    return Response(status_code=416, headers={"content-range": f"bytes */{len(audio)}"})


@router.get("/capabilities")
async def capabilities(request: Request) -> dict:
    p = _providers(request)

    async def cap(live, fallback):
        return {"provider": live.name, "live": True} if await _up(live) else {"provider": fallback, "live": False}

    stt, tts = await cap(p.stt_live, "scripted"), await cap(p.tts_live, "prerecorded")
    live = p.extraction_live
    cloud = await live.status() if getattr(live, "external", False) else None
    if cloud:
        ext = {"provider": live.name if cloud["live"] else "rules", "live": cloud["live"], "cloud": cloud["state"]}
    else:
        ext = await cap(live, "rules")
    stt["languages"] = _stt_languages(p.stt_live) if stt["live"] else []  # the frontend shows the mic only for these
    tts["languages"] = _speech_languages(p.tts_live) if tts["live"] else []
    lives = [c["live"] for c in (stt, ext, tts)]
    available = set(list_demo_languages())
    return {
        "mode": "live" if all(lives) else "mixed" if any(lives) else "demo",
        "stt": stt, "extraction": ext, "tts": tts,
        "external_audio": any(getattr(x, "external", False) for x in (p.stt_live, p.tts_live) if x),
        "storage": request.app.state.storage.as_dict(),
        "services": await _services(request, cloud),
        "supervisor_auth": bool(request.app.state.settings.supervisor_password),
        "languages": [{"code": l.code, "name_native": l.name_native, "name_en": l.name_en, "dir": l.dir,
                       "status": "available" if l.code in available else "planned"} for l in load_registry()],
    }


def _speech_languages(tts) -> list[str]:
    langs = getattr(tts, "supported_languages", None)
    available = list_demo_languages()
    return list(available) if langs is None else [code for code in langs if code in available]


def _database(request: Request) -> dict:
    storage = request.app.state.storage.as_dict()
    try:
        with request.app.state.sessions() as session:
            session.execute(sql("SELECT 1"))
        ok, detail = True, storage.get("detail")
    except Exception as exc:  # never the URL or password: only what kind of failure
        ok, detail = False, f"the database did not answer ({type(exc).__name__})"
    return {"ok": ok, "provider": storage["provider"], "backend": storage["backend"], "fallback": storage["fallback"],
            "detail": detail}


async def _services(request: Request, cloud: dict | None) -> dict:
    """Each service from a real check (a health call, a model list, a query), never from configuration alone."""
    p = _providers(request)
    stt = p.stt_live
    if stt is None:
        asr = {"ok": False, "configured": False, "provider": None, "languages": [],
               "detail": "not configured: start the speech recognition service and set ASR_URL"}
    else:
        ok = await _up(stt)
        detail = None if ok else ((await stt.status()).get("detail") if hasattr(stt, "status") else "not available")
        asr = {"ok": ok, "configured": True, "provider": stt.name, "languages": _stt_languages(stt) if ok else [],
               "detail": detail}
        if (english := getattr(stt, "english", None)) is not None:
            asr["english"] = english
    live = p.extraction_live
    if cloud is not None:
        ollama = {"ok": False, "configured": False}
        gemma = {"ok": cloud["live"], "configured": True, "model": cloud["model"], "provider": cloud["provider"],
                 "detail": cloud["detail"]}
    elif live is None:
        off = "Gemma is off (GEMMA_ENABLED=false or EXTRACTION_PROVIDER=rules)"
        ollama = {"ok": False, "configured": False, "url": None, "detail": off}
        gemma = {"ok": False, "configured": False, "model": None, "installed": False, "loaded": False, "detail": off}
    else:
        st = await live.status()
        reachable, installed = bool(st.get("reachable")), bool(st.get("reachable") and st.get("model_installed"))
        ollama = {"ok": reachable, "configured": True, "url": st.get("base_url"),
                  "detail": None if reachable else st.get("detail")}
        gemma = {"ok": installed, "configured": True, "model": st.get("model"), "installed": installed,
                 "loaded": bool(st.get("loaded")), "detail": None if installed else st.get("detail")}
    tts = p.tts_live
    if tts is None:
        speech = {"ok": False, "configured": False, "provider": None, "model": None, "languages": [],
                  "detail": "not configured: start the text-to-speech service and set TTS_URL"}
    else:
        st = await tts.status() if hasattr(tts, "status") else {"ok": await _up(tts)}
        ok = bool(st.get("ok"))
        speech = {"ok": ok, "configured": True, "provider": tts.name, "model": st.get("model"),
                  "languages": _speech_languages(tts) if ok else [], "detail": None if ok else st.get("detail")}
    return {"api": {"ok": True}, "database": _database(request), "asr": asr, "ollama": ollama, "gemma": gemma,
            "tts": speech}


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
