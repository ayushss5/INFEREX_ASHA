"""Resolves which provider serves each capability, with per-capability fallback to the demo implementation."""

import asyncio
import contextvars
import logging
import time
import uuid
from collections import OrderedDict
from dataclasses import asdict, dataclass, field

from app.config import Settings
from app.providers.base import ProviderError
from app.providers.extract_rules import RuleExtractor
from app.providers.stt_scripted import ScriptedSTT
from app.providers.tts_prerecorded import PrerecordedTTS

log = logging.getLogger("bolo.providers")


@dataclass
class InferenceRecord:
    """What actually produced one extraction/interpretation result. Never contains transcript text.

    engine: "gemma" (real model output was used) · "ollama-model" (another Ollama model) · "rules" (rule-based:
    demo mode or fallback) · "deterministic-yes-no" (live mode, but a plain yes/no/don't-know decided locally)."""
    op: str
    provider_selected: str
    model: str | None = None
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    lang: str | None = None
    engine: str = "rules"
    request_sent: bool = False
    reached_ollama: bool = False             # Ollama answered it (HTTP response received)
    reached_gateway: bool = False
    inference_completed: bool = False
    schema_validation: str = "not_run"       # ok | invalid | not_run
    fallback: bool = False
    fallback_reason: str | None = None
    duration_ms: int = 0
    model_duration_ms: int | None = None
    fields: dict | None = None               # application validation of the resulting visit

    @property
    def provider_label(self) -> str:
        return self.provider_selected if self.engine in ("gemma", "ollama-model") else self.engine

    def as_dict(self) -> dict:
        return asdict(self)


# set for the duration of one provider call, so the live provider can record what really happened
current_inference: contextvars.ContextVar[InferenceRecord | None] = contextvars.ContextVar("current_inference", default=None)


@dataclass
class Providers:
    scripted_stt: ScriptedSTT
    rules: RuleExtractor
    prerecorded: PrerecordedTTS
    stt_live: object | None = None
    extraction_live: object | None = None
    tts_live: object | None = None
    live_timeout_s: float = 30.0
    recent_speech: "OrderedDict[str, tuple[str, str]]" = field(default_factory=OrderedDict)
    speech_audio: "OrderedDict[str, bytes]" = field(default_factory=OrderedDict)   # synthesised WAVs, by speech key
    speech_jobs: dict = field(default_factory=dict)                                # key -> running synthesis task

    async def call_extraction(self, method: str, *args, demo: bool = False,
                              cloud_consent: bool = False) -> tuple[object, InferenceRecord]:
        """Try the live extractor (if any) with a timeout; fall back to rules. Returns (result, InferenceRecord)."""
        cloud_declined = getattr(self.extraction_live, "external", False) and not cloud_consent
        live = None if demo or cloud_declined else self.extraction_live
        rec = InferenceRecord(op=method, provider_selected=live.name if live is not None else self.rules.name,
                              model=getattr(live, "model", None))
        token = current_inference.set(rec)
        started = time.monotonic()
        try:
            if live is None and not demo and not cloud_declined:
                rec.fallback, rec.fallback_reason = True, "Gemma disabled"
            elif live is not None and hasattr(live, "available") and not await live.available():
                rec.fallback, rec.fallback_reason = True, "model unavailable"
            elif live is not None:
                try:
                    result = await asyncio.wait_for(getattr(live, method)(*args), self.live_timeout_s)
                    if rec.engine == "rules":       # a live provider that does not report its engine
                        rec.engine = live.name
                    return result, rec
                except Exception as exc:  # any live failure must not break the flow
                    rec.fallback = True
                    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
                        rec.fallback_reason = f"timeout after {self.live_timeout_s:g} s"
                    elif rec.schema_validation == "invalid":
                        rec.fallback_reason = "invalid model output"
                    elif isinstance(exc, ProviderError) and getattr(live, "external", False):
                        rec.fallback_reason = "cloud extraction unavailable"
                    elif isinstance(exc, ProviderError) and not rec.reached_ollama:
                        rec.fallback_reason = "model unreachable"
                    else:
                        rec.fallback_reason = type(exc).__name__
                    log.warning("live extraction failed (%s); using rules", rec.fallback_reason)
            rec.engine = "rules"
            return await getattr(self.rules, method)(*args), rec
        finally:
            current_inference.reset(token)
            rec.duration_ms = int((time.monotonic() - started) * 1000)

    def remember_speech(self, key: str, text: str, lang: str) -> None:
        self.recent_speech[key] = (text, lang)
        while len(self.recent_speech) > 500:
            self.recent_speech.popitem(last=False)

    async def can_speak(self, lang: str) -> bool:
        """The live voice is up and speaks this language (cached health check: cheap)."""
        tts = self.tts_live
        if tts is None or (hasattr(tts, "available") and not await tts.available()):
            return False
        langs = getattr(tts, "supported_languages", None)
        return langs is None or lang in langs

    def prefetch_speech(self, key: str) -> None:
        """Start synthesising a question as soon as it is planned, so its audio is ready sooner. Runs once per key."""
        if key in self.speech_audio or key in self.speech_jobs or key not in self.recent_speech or self.tts_live is None:
            return
        job = self.speech_jobs[key] = asyncio.create_task(self._synthesise(key))
        job.add_done_callback(lambda t: t.cancelled() or t.exception())  # a failed prefetch is retried on request

    async def _synthesise(self, key: str) -> bytes:
        text, lang = self.recent_speech[key]
        try:
            audio = await self.tts_live.speak(text, lang)
            self.speech_audio[key] = audio
            while len(self.speech_audio) > 64:
                self.speech_audio.popitem(last=False)
            return audio
        finally:
            self.speech_jobs.pop(key, None)

    async def speech(self, key: str) -> bytes | None:
        """Audio for a remembered question: cached, being synthesised, or synthesised now. None if the key is unknown.
        Raises ProviderError if synthesis fails (the text stays on screen; the visit goes on)."""
        if key in self.speech_audio:
            self.speech_audio.move_to_end(key)
            return self.speech_audio[key]
        if key not in self.recent_speech or self.tts_live is None:
            return None
        job = self.speech_jobs.get(key)
        if job is None or job.get_loop() is not asyncio.get_running_loop():
            job = self.speech_jobs[key] = asyncio.create_task(self._synthesise(key))
        return await asyncio.shield(job)


def resolve(settings: Settings) -> Providers:
    providers = Providers(scripted_stt=ScriptedSTT(), rules=RuleExtractor(), prerecorded=PrerecordedTTS(settings.demo_dir),
                          live_timeout_s=settings.gemma_timeout_s)
    mode = settings.extraction_provider
    if settings.gemma_enabled and mode in ("auto", "ollama", "judge") and settings.ollama_url:
        from app.providers.extract_ollama import OllamaExtractor

        providers.extraction_live = OllamaExtractor(settings.ollama_url, settings.ollama_model,
                                                    keep_alive=settings.gemma_keep_alive, api_key=settings.ollama_api_key)
    elif mode == "cloud" or (mode == "judge" and settings.cloud_gemma_gateway_url):
        from app.providers.extract_cloud import DEADLINE, CloudGemmaExtractor

        providers.extraction_live = CloudGemmaExtractor(settings.cloud_gemma_gateway_url or "")
        providers.live_timeout_s = DEADLINE + 1
    if settings.asr_url:
        from app.providers.stt_indicconformer import IndicConformerSTT

        providers.stt_live = IndicConformerSTT(settings.asr_url, settings.asr_timeout_s, api_key=settings.asr_api_key)
    if settings.tts_url:
        from app.providers.tts_ai4bharat import AI4BharatTTS

        providers.tts_live = AI4BharatTTS(settings.tts_url, settings.tts_timeout_s, api_key=settings.tts_api_key)
    return providers
