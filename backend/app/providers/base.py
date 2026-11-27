"""Provider interfaces. Each capability has an always-available demo implementation and optional live ones."""

from typing import Protocol

from app.schemas import TurnResult, Visit


class ProviderError(RuntimeError):
    pass


class NoClip(ProviderError):
    pass


class STTProvider(Protocol):
    name: str
    live: bool

    async def transcribe(self, wav: bytes, lang: str) -> str: ...


class ExtractionProvider(Protocol):
    name: str
    live: bool

    async def extract(self, transcript: str, pack, worker_id: str) -> Visit: ...

    async def interpret(self, visit: Visit, utterance: str, expecting: dict, pack) -> TurnResult: ...


class TTSProvider(Protocol):
    name: str
    live: bool

    async def speak(self, text: str, lang: str) -> bytes | None: ...
