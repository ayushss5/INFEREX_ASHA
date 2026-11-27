"""Resolves which provider serves each capability, with per-capability fallback to the demo implementation."""

import asyncio
import logging
from collections import OrderedDict
from dataclasses import dataclass, field

from app.config import Settings
from app.providers.extract_rules import RuleExtractor
from app.providers.stt_scripted import ScriptedSTT
from app.providers.tts_prerecorded import PrerecordedTTS

log = logging.getLogger("bolo.providers")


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

    async def call_extraction(self, method: str, *args):
        """Try the live extractor (if any) with a timeout; fall back to rules. Returns (result, provider_name, fell_back)."""
        live = self.extraction_live
        if live is not None and hasattr(live, "available") and not await live.available():
            return await getattr(self.rules, method)(*args), self.rules.name, True
        if live is not None:
            try:
                fn = getattr(self.extraction_live, method)
                return await asyncio.wait_for(fn(*args), self.live_timeout_s), self.extraction_live.name, False
            except Exception as exc:  # any live failure must not break the flow
                log.warning("live extraction failed (%s); using rules", type(exc).__name__)
                return await getattr(self.rules, method)(*args), self.rules.name, True
        return await getattr(self.rules, method)(*args), self.rules.name, False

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
