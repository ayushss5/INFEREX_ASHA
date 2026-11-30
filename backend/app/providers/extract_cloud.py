"""Send opted-in, fictional visit text to the configured HTTPS gateway."""

import asyncio
import time

import httpx
from pydantic import ValidationError

from app.engine.turn import interpret_turn_rules
from app.lang.yesno import classify_short
from app.providers.base import ProviderError
from app.providers.cloud_contract import (GATEWAY_STATUS_HEADER, MAX_BODY, MAX_ENTRIES, MODEL, CloudExtraction, CloudTurn, InferenceInput, TurnContext,
                                          bounded_json, field_paths, retry_after)
from app.providers.extract_ollama import _valid_paths, turn_from_draft, visit_from_draft
from app.providers.registry import current_inference

DEADLINE = 24


class CloudGemmaExtractor:
    name = f"cloud-gemma:{MODEL}"
    model = MODEL
    external = True
    live = True

    def __init__(self, url: str, transport: httpx.AsyncBaseTransport | None = None):
        try:
            parsed = httpx.URL(url)
            self.url = parsed if (parsed.scheme == "https" and parsed.host and not parsed.userinfo
                                  and parsed.raw_path == b"/" and not parsed.fragment) else None
        except (httpx.InvalidURL, ValueError):
            self.url = None
        self.transport = transport
        self.state = "connecting" if self.url else "configuration"
        self._retry_at = 0.0
        self._last_success = None
        self._observations = 0
        self._probe_task: asyncio.Task | None = None
        self._probe_started = False

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.url, timeout=httpx.Timeout(DEADLINE, connect=3),
                                 transport=self.transport, trust_env=False)

    async def status(self) -> dict:
        if self.url and not self._probe_started:
            # Wake the gateway once when the app is opened. Capability polling stays local thereafter.
            self._probe_started = True
            self._probe_task = asyncio.create_task(self._probe(self._observations))
        state = self.state
        if self._last_success is not None and time.monotonic() - self._last_success > 14 * 60 and state == "available":
            state = "unverified"
        live = state == "available"
        return {"provider": "cloud-gemma", "enabled": True, "model": MODEL, "live": live, "state": state,
                "reachable": state in ("available", "unverified")}

    async def _probe(self, observations: int) -> None:
        try:
            async with asyncio.timeout(3), self._client() as client, client.stream("GET", "/health") as res:
                res.raise_for_status()
                data = await bounded_json(res)
            if data["service"] != "bolo-gemma-gateway" or data["model"] != MODEL:
                raise ValueError("unexpected gateway")
            state = "unverified" if data["configured"] is True else "configuration"
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError, RecursionError):
            state = "unavailable"
        if observations == self._observations:
            self.state = state
            if state == "configuration":
                self._retry_at = time.monotonic() + 60

    async def available(self) -> bool:
        return self.url is not None and time.monotonic() >= self._retry_at

    def _failed(self, delay: int, state: str = "unavailable") -> None:
        self.state = state
        self._retry_at = max(self._retry_at, time.monotonic() + delay)

    async def _request(self, data: InferenceInput, schema: type[CloudExtraction] | type[CloudTurn]):
        body = data.model_dump_json(exclude_none=True).encode()
        if len(body) > MAX_BODY:
            raise ProviderError("cloud request exceeds limits")
        rec = current_inference.get()
        self._observations += 1
        try:
            async with asyncio.timeout(DEADLINE), self._client() as client:
                if rec:
                    rec.request_sent = True
                async with client.stream("POST", "/v1/extract", content=body,
                                         headers={"content-type": "application/json"}) as res:
                    if rec:
                        rec.reached_gateway = True
                    if res.status_code != 200:
                        delay = retry_after(res.headers.get("retry-after"), 60 if res.status_code == 429 else 8)
                        state = "configuration" if res.headers.get(GATEWAY_STATUS_HEADER) == "configuration" else "unavailable"
                        self._failed(delay, state)
                        if res.status_code == 502 and rec:
                            rec.schema_validation = "invalid"
                        raise ProviderError("cloud gateway did not return an inference result")
                    payload = await bounded_json(res)
            if payload["model"] != MODEL:
                raise ValueError("unexpected gateway model")
            result = schema.model_validate(payload["result"])
            if data.turn and isinstance(result, CloudTurn) and {op.path for op in result.ops}.difference(field_paths(data.turn.entries)):
                raise ValueError("invalid gateway output path")
        except (httpx.HTTPError, TimeoutError):
            self._failed(8)
            raise ProviderError("cloud gateway unreachable") from None
        except (ValueError, KeyError, TypeError, RecursionError):
            self._failed(8)
            if rec:
                rec.schema_validation = "invalid"
            raise ProviderError("invalid cloud model output") from None
        self._last_success = time.monotonic()
        if self._last_success >= self._retry_at:
            self.state = "available"
        if rec:
            rec.inference_completed = True
            rec.schema_validation = "ok"
            rec.engine = "gemma"
        return result

    async def extract(self, transcript, pack, worker_id):
        try:
            data = InferenceInput(fictional=True, language=pack.code, transcript=transcript)
        except ValidationError:
            raise ProviderError("cloud request exceeds limits") from None
        return visit_from_draft(await self._request(data, CloudExtraction), pack, worker_id)

    async def interpret(self, visit, utterance, expecting, pack):
        if classify_short(utterance, pack) in {"yes", "no", "dont_know"}:
            if rec := current_inference.get():
                rec.engine = "deterministic-yes-no"
            return interpret_turn_rules(visit, utterance, expecting, pack)
        if len(visit.entries) > MAX_ENTRIES:
            raise ProviderError("cloud request exceeds limits")
        entries = [entry.type for entry in visit.entries]
        # The gateway gets visit-local ordinals and types only. Real record IDs, values, and history stay local.
        paths = field_paths(entries)
        original_paths = _valid_paths(visit)
        local_to_cloud = dict(zip(original_paths, paths))
        cloud_to_local = dict(zip(paths, original_paths))
        kind = expecting.get("kind")
        kind = kind if kind in ("answer", "confirm", "correction") else "other"
        try:
            data = InferenceInput(fictional=True, language=pack.code, transcript=utterance,
                                  turn=TurnContext(entries=entries, kind=kind,
                                                   path=local_to_cloud.get(expecting.get("path")) if kind == "answer" else None))
        except (TypeError, ValidationError):
            raise ProviderError("cloud request exceeds limits") from None
        draft = await self._request(data, CloudTurn)
        for op in draft.ops:
            op.path = cloud_to_local[op.path]
        return turn_from_draft(draft, expecting)
