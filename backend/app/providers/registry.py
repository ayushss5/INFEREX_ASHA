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
    request_sent: bool = False               # a request went to Ollama
    reached_ollama: bool = False             # Ollama answered it (HTTP response received)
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

    async def call_extraction(self, method: str, *args) -> tuple[object, InferenceRecord]:
        """Try the live extractor (if any) with a timeout; fall back to rules. Returns (result, InferenceRecord)."""
        live = self.extraction_live
        rec = InferenceRecord(op=method, provider_selected=live.name if live is not None else self.rules.name,
                              model=getattr(live, "model", None))
        token = current_inference.set(rec)
        started = time.monotonic()
        try:
            if live is not None and hasattr(live, "available") and not await live.available():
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


def resolve(settings: Settings) -> Providers:
    providers = Providers(scripted_stt=ScriptedSTT(), rules=RuleExtractor(), prerecorded=PrerecordedTTS(settings.demo_dir),
                          live_timeout_s=settings.gemma_timeout_s)
    if settings.gemma_enabled and settings.extraction_provider in ("auto", "ollama") and settings.ollama_url:
        from app.providers.extract_ollama import OllamaExtractor

        providers.extraction_live = OllamaExtractor(settings.ollama_url, settings.ollama_model,
                                                    keep_alive=settings.gemma_keep_alive)
    if settings.asr_url:
        from app.providers.stt_indicconformer import IndicConformerSTT

        providers.stt_live = IndicConformerSTT(settings.asr_url, settings.asr_timeout_s)
    return providers
