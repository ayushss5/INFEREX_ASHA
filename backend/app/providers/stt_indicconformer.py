"""Client for the local ASR sidecar, which routes English separately from IndicConformer.

The sidecar owns the model and the Hugging Face token; this client only sends the WAV the browser recorded
(16 kHz mono 16-bit PCM) and the language code. Status codes from the sidecar:
200 transcript · 422 language not supported · 400/413 audio rejected · 503 model not loaded · other = failure.
Transcripts and audio are never logged or put into exception messages.
"""

import time

import httpx

from app.providers.base import ProviderError

HEALTH_TIMEOUT_S = 1.0
HEALTH_CACHE_S = 30.0


class UnsupportedLanguage(ProviderError):
    def __init__(self, lang: str):
        super().__init__(f"indicconformer: language {lang!r} is not supported")
        self.lang = lang


class InvalidAudio(ProviderError):
    pass


class TranscriptionFailed(ProviderError):
    """The service is up but failed on this recording (HTTP 500): worth another try, not a reason to give up on it."""


class IndicConformerSTT:
    name = "ai4bharat-indicconformer"
    live = True

    def __init__(self, url: str, timeout_s: float, transport: httpx.AsyncBaseTransport | None = None,
                 api_key: str | None = None):
        self.url, self.timeout_s, self.transport = url.rstrip("/"), timeout_s, transport
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.supported_languages: tuple[str, ...] = ()
        self.english: dict | None = None
        self.detail: str | None = None
        self._available: tuple[float, bool] | None = None

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.url, timeout=timeout, transport=self.transport, headers=self.headers)

    def _mark(self, ok: bool, detail: str | None = None) -> None:
        self._available, self.detail = (time.monotonic(), ok), None if ok else detail

    async def available(self) -> bool:
        """True only if the sidecar answers /health with the model loaded. Cached for 30 s (both outcomes)."""
        if self._available is not None and time.monotonic() - self._available[0] < HEALTH_CACHE_S:
            return self._available[1]
        detail = None
        try:
            async with self._client(HEALTH_TIMEOUT_S) as c:
                health = (await c.get("/health")).json()
            ok = health.get("ok") is True and health.get("loaded") is True
            langs = health.get("languages")
            if isinstance(langs, list) and all(isinstance(code, str) for code in langs):
                self.supported_languages = tuple(langs)
            english = health.get("english")
            self.english = english if isinstance(english, dict) else None
            if not ok:
                detail = health.get("detail") if isinstance(health.get("detail"), str) else "the speech model is not loaded"
        except Exception:  # sidecar down, slow, or not speaking our protocol: simply not available
            ok, detail = False, f"the speech recognition service is not reachable at {self.url}"
        self._mark(ok, detail)
        return ok

    async def status(self) -> dict:
        ok = await self.available()
        return {"ok": ok, "detail": self.detail}

    async def transcribe(self, wav: bytes, lang: str) -> str:
        files = {"audio": ("speech.wav", wav, "audio/wav")}
        try:
            async with self._client(self.timeout_s) as c:
                res = await c.post("/transcribe", data={"lang": lang}, files=files)
        except httpx.HTTPError as exc:
            self._mark(False, f"the speech recognition service is not reachable at {self.url}")
            raise ProviderError(f"indicconformer: {type(exc).__name__}") from exc
        if res.status_code == 422:
            raise UnsupportedLanguage(lang)
        if res.status_code in (400, 413):
            raise InvalidAudio(f"indicconformer: audio rejected (HTTP {res.status_code})")
        if res.status_code == 503:
            if lang == "en":
                self._available = None  # Refresh readiness without marking IndicConformer down.
            else:
                self._mark(False, "the speech model is not loaded")
        if res.status_code == 500:
            raise TranscriptionFailed("indicconformer: HTTP 500")
        if res.status_code != 200:
            raise ProviderError(f"indicconformer: HTTP {res.status_code}")
        try:
            text = res.json()["text"]
        except (ValueError, KeyError, TypeError) as exc:
            raise TranscriptionFailed("indicconformer: malformed response") from exc
        if not isinstance(text, str):
            raise TranscriptionFailed("indicconformer: malformed response")
        return text.strip()
