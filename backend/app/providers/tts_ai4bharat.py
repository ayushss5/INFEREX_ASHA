"""Live text-to-speech: AI4Bharat TTS, served by the tts/ sidecar running natively on the host (scripts/run-tts.sh).

Contract with the sidecar:
  GET  /health      -> {"ok", "model", "languages", "loaded", "detail", "device", "sample_rate"}
  POST /synthesize  JSON {"text", "lang"} -> 200 audio/wav · 422 language not supported · 400 bad text ·
                    503 model not loaded · 500 synthesis failed
Speech is a convenience: it never changes a visit and never authorises anything. Text is never logged or put into
exception messages.
"""

import time

import httpx

from app.providers.base import ProviderError

HEALTH_TIMEOUT_S = 1.0
HEALTH_CACHE_OK_S = 30.0
HEALTH_CACHE_FAIL_S = 5.0


class SpeechUnsupportedLanguage(ProviderError):
    pass


class AI4BharatTTS:
    name = "ai4bharat-tts"
    live = True

    def __init__(self, url: str, timeout_s: float, transport: httpx.AsyncBaseTransport | None = None,
                 api_key: str | None = None):
        self.url, self.timeout_s, self.transport = url.rstrip("/"), timeout_s, transport
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.supported_languages: tuple[str, ...] = ()
        self.model: str | None = None
        self.detail: str | None = None
        self._checked: tuple[float, bool] | None = None

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.url, timeout=timeout, transport=self.transport, headers=self.headers)

    def _mark(self, ok: bool, detail: str | None = None) -> None:
        self._checked, self.detail = (time.monotonic(), ok), detail

    async def available(self) -> bool:
        """True only if the sidecar answers /health with its model loaded (success cached 30 s, failure 5 s)."""
        if self._checked is not None:
            at, ok = self._checked
            if time.monotonic() - at < (HEALTH_CACHE_OK_S if ok else HEALTH_CACHE_FAIL_S):
                return ok
        try:
            async with self._client(HEALTH_TIMEOUT_S) as c:
                health = (await c.get("/health")).json()
        except Exception:
            self._mark(False, f"the speech service is not reachable at {self.url}")
            return False
        langs = health.get("languages")
        if isinstance(langs, list) and all(isinstance(x, str) for x in langs):
            self.supported_languages = tuple(langs)
        self.model = health.get("model") if isinstance(health.get("model"), str) else None
        ok = health.get("ok") is True and health.get("loaded") is True
        detail = health.get("detail") if isinstance(health.get("detail"), str) else None
        self._mark(ok, None if ok else detail or "the speech model is not loaded")
        return ok

    async def status(self) -> dict:
        ok = await self.available()
        return {"ok": ok, "configured": True, "provider": self.name, "model": self.model,
                "languages": list(self.supported_languages) if ok else [], "detail": self.detail}

    async def speak(self, text: str, lang: str) -> bytes:
        try:
            async with self._client(self.timeout_s) as c:
                res = await c.post("/synthesize", json={"text": text, "lang": lang})
        except httpx.HTTPError as exc:
            self._mark(False, f"the speech service is not reachable at {self.url}")
            raise ProviderError(f"tts: {type(exc).__name__}") from exc
        if res.status_code == 422:
            raise SpeechUnsupportedLanguage(f"tts: language {lang!r} is not supported")
        if res.status_code == 503:
            self._mark(False, "the speech model is not loaded")
        if res.status_code != 200:
            raise ProviderError(f"tts: HTTP {res.status_code}")
        audio = res.content
        if not audio.startswith(b"RIFF") or audio[8:12] != b"WAVE":
            raise ProviderError("tts: the response is not a WAV file")
        return audio
