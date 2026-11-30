import asyncio
import json
import time
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import gemma_gateway
from app.gemma_gateway import GOOGLE_URL, create_app as create_gateway
from app.main import create_app
from app.providers.cloud_contract import MAX_BODY, MODEL, retry_after
from app.providers.extract_cloud import CloudGemmaExtractor
from app.providers.extract_ollama import OllamaExtractor
from app.providers.registry import resolve
from app.schemas import Visit

FAKE_KEY = "sentinel-test-key"
REPORTS = {
    "en": ("I visited 12 houses in Rampur.", "Rampur", "12 houses", "Yes"),
    "hi": ("रामपुर में 12 घर गई।", "रामपुर", "12 घर", "हाँ"),
    "bn": ("রামপুরে 12 বাড়ি গিয়েছি।", "রামপুর", "12 বাড়ি", "হ্যাঁ"),
}
BODY = {"fictional": True, "language": "en", "transcript": REPORTS["en"][0]}


def draft(village="Rampur", count=12, count_quote="12 houses"):
    return {"village": {"value": village, "evidence": village, "confidence": 1},
            "households_visited": {"value": count, "evidence": count_quote, "confidence": 1},
            "entries": []}


def generated(result, *, model=MODEL, finish="STOP"):
    return httpx.Response(200, json={
        "modelVersion": model,
        "candidates": [{"finishReason": finish, "content": {"parts": [
            {"thought": True, "text": "discard the private reasoning"},
            {"text": "```json\n" + json.dumps(result) + "\n```"},
        ]}}],
    })


@pytest.mark.parametrize("change", [
    {"model": "other"}, {"prompt": "arbitrary"}, {"generationConfig": {}}, {"language": "fr"},
    {"fictional": False}, {"fictional": 1}, {"transcript": " "}, {"transcript": "a" * 2401},
    {"turn": {"kind": "answer", "path": "entries/0/symptoms", "entries": []}},
    {"turn": {"kind": "confirm", "entries": [], "record": {"worker_id": "private"}}},
])
def test_gateway_rejects_inputs_without_echo_or_upstream_requests(change):
    def upstream(_):
        pytest.fail("rejected request reached upstream")

    with TestClient(create_gateway(api_key=FAKE_KEY, transport=httpx.MockTransport(upstream))) as client:
        response = client.post("/v1/extract", json={**BODY, **change})
        assert response.status_code == 422
        assert response.json() == {"detail": "invalid inference request"}
        assert client.get("/docs").status_code == 404


def test_gateway_rejects_oversized_stream_and_handles_missing_key():
    with TestClient(create_gateway(api_key=FAKE_KEY)) as client:
        result = client.post("/v1/extract", content=iter([b" " * MAX_BODY, b" "]),
                             headers={"content-type": "application/json"})
        assert result.status_code == 413
        assert client.post("/v1/extract", content=b".", headers={"content-length": "16385",
                           "content-type": "application/json"}).status_code == 413
        assert client.post("/v1/extract", content=b".").status_code == 415
    with TestClient(create_gateway(api_key="")) as client:
        assert client.get("/health").json()["configured"] is False
        result = client.post("/v1/extract", json=BODY)
        assert result.status_code == 503 and result.headers["retry-after"] == "300"


@pytest.mark.parametrize("status,expected", [(401, 503), (403, 503), (429, 429), (503, 503)])
def test_gateway_honors_retry_after_and_redacts_upstream_errors(status, expected, caplog):
    calls = []

    def upstream(request):
        calls.append(request)
        return httpx.Response(status, headers={"Retry-After": "45"},
                              json={"error": f"{FAKE_KEY}: {BODY['transcript']}"})

    with TestClient(create_gateway(api_key=FAKE_KEY, transport=httpx.MockTransport(upstream))) as client:
        for _ in range(2):
            result = client.post("/v1/extract", json=BODY)
            assert result.status_code == expected
            assert int(result.headers["retry-after"]) >= 44
            assert FAKE_KEY not in result.text and BODY["transcript"] not in result.text
    assert len(calls) == 1
    assert FAKE_KEY not in caplog.text and BODY["transcript"] not in caplog.text


def test_gateway_limits_and_releases_concurrent_requests(monkeypatch):
    monkeypatch.setattr(gemma_gateway, "REQUESTS_PER_MINUTE", 2)
    monkeypatch.setattr(gemma_gateway, "MAX_CONCURRENT", 1)

    async def exercise():
        entered, release = asyncio.Event(), asyncio.Event()

        async def upstream(_):
            entered.set()
            await release.wait()
            return generated(draft())

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_gateway(api_key=FAKE_KEY, transport=httpx.MockTransport(upstream))),
            base_url="https://test.invalid",
        ) as client:
            first = asyncio.create_task(client.post("/v1/extract", json=BODY))
            await entered.wait()
            assert (await client.post("/v1/extract", json=BODY)).status_code == 429
            release.set()
            assert (await first).status_code == 200
            assert (await client.post("/v1/extract", json=BODY)).status_code == 200
            assert (await client.post("/v1/extract", json=BODY)).status_code == 429

    asyncio.run(exercise())


@pytest.mark.parametrize("output", [
    generated(draft(), model="other"),
    generated(draft(), finish="MAX_TOKENS"),
    generated({**draft(), "unexpected": "text"}),
    generated({**draft(), "entries": [{"type": "home_visit", "person_name": {"value": True}}]}),
    httpx.Response(200, content=b"x" * 65_537),
])
def test_gateway_rejects_unusable_model_responses(output):
    with TestClient(create_gateway(api_key=FAKE_KEY, transport=httpx.MockTransport(lambda _: output))) as client:
        assert client.post("/v1/extract", json=BODY).json() == {"detail": "invalid provider output"}


def app_with_cloud(settings, gateway_transport):
    app = create_app(settings.model_copy(update={"extraction_provider": "cloud",
                                                 "cloud_gemma_gateway_url": "https://test.invalid"}))
    cloud = app.state.providers.extraction_live
    cloud.transport = gateway_transport
    return app, cloud


@pytest.mark.parametrize("lang", list(REPORTS))
def test_fictional_cloud_workflow_has_explicit_consent_and_signed_idempotent_save(settings, lang, caplog):
    report, village, count_quote, yes_text = REPORTS[lang]
    google_calls = []

    def google(req):
        google_calls.append(req)
        assert str(req.url) == GOOGLE_URL
        assert req.headers["x-goog-api-key"] == FAKE_KEY
        body = json.loads(req.content)
        assert body["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "minimal"}
        assert report in body["contents"][0]["parts"][0]["text"]
        assert "systemInstruction" in body
        return generated(draft(village, count_quote=count_quote))

    gateway = create_gateway(api_key=FAKE_KEY, transport=httpx.MockTransport(google))
    app, cloud = app_with_cloud(settings, httpx.ASGITransport(app=gateway))
    with TestClient(app) as client:
        worker = client.post("/api/workers", json={"display_name": "Fictional Worker",
                            "village": village, "language": lang}).json()
        payload = {"lang": lang, "worker_id": worker["id"], "transcript": report}
        assert client.get("/api/capabilities").json()["extraction"]["live"] is False
        assert client.post("/api/visit/start", json=payload).json()["provider"]["extraction"] == "rules"
        assert client.post("/api/visit/start", json={**payload, "demo": True, "cloud_consent": True}).json()[
            "provider"]["extraction"] == "rules"
        assert client.post("/api/visit/start", json={**payload, "cloud_consent": "true"}).status_code == 422
        assert not google_calls

        result = client.post("/api/visit/start", json={**payload, "cloud_consent": True}).json()
        assert result["provider"] == {"extraction": f"cloud-gemma:{MODEL}", "fell_back": False}
        assert result["inference"]["reached_gateway"] and not result["inference"]["reached_ollama"]
        assert result["inference"]["schema_validation"] == "ok"
        assert client.get("/api/health/extraction").json()["state"] == "available"
        assert result["next"]["path"] == "illness_reported"
        assert result["visit"]["households_visited"]["status"] == "confirmed"
        assert client.put(f"/api/visits/{result['visit']['id']}", json=result["visit"]).status_code == 422
        no_text = {"en": "No", "hi": "नहीं", "bn": "না"}[lang]
        result = client.post("/api/visit/turn", json={**payload, "transcript": no_text, "visit": result["visit"],
                             "expecting": {"kind": "answer", "path": "illness_reported"}}).json()
        assert result["next"]["kind"] == "readback"
        confirm = {**payload, "cloud_consent": True, "transcript": yes_text, "visit": result["visit"],
                   "expecting": {"kind": "confirm", "readback": result["next"]["readback_token"]}}
        stale = {**confirm, "expecting": {"kind": "confirm", "readback": "stale"}}
        assert client.post("/api/visit/turn", json=stale).json()["next"]["kind"] != "ready_to_save"
        final = client.post("/api/visit/turn", json=confirm).json()
        assert final["next"]["kind"] == "ready_to_save"
        assert final["provider"]["extraction"] == "deterministic-yes-no"
        visit = final["visit"]
        assert client.put(f"/api/visits/{visit['id']}", json=visit).json()["created"]
        assert not client.put(f"/api/visits/{visit['id']}", json=visit).json()["created"]
        assert len(client.get(f"/api/visits?worker_id={worker['id']}").json()) == 1
    assert len(google_calls) == 1
    assert worker["id"] not in google_calls[0].content.decode()
    assert FAKE_KEY not in caplog.text and report not in caplog.text


@pytest.mark.parametrize("lang,name,symptom,duration,facility", [
    ("en", "Lila", "cough", "Two months", "PHC"),
    ("hi", "गीता", "खांसी", "दो महीने", "पी एच सी"),
    ("bn", "রিনা", "কাশি", "দুই মাস", "পি এইচ সি"),
])
@pytest.mark.parametrize("hosted", [True, False])
def test_household_report_cannot_bypass_illness_clarification(settings, lang, name, symptom, duration, facility, hosted):
    report, village, count_quote, yes = REPORTS[lang]

    def google(request):
        if not hosted:
            return httpx.Response(503, headers={"Retry-After": "10"})
        input_text = json.loads(request.content)["contents"][0]["parts"][0]["text"]
        if report in input_text:
            return generated(draft(village, count_quote=count_quote))
        return generated({"intent": "answer", "ops": [{"op": "set", "path": "entries/0/symptoms",
                                                        "value": symptom, "evidence": symptom}]})

    gateway = create_gateway(api_key=FAKE_KEY, transport=httpx.MockTransport(google))
    app, _ = app_with_cloud(settings, httpx.ASGITransport(app=gateway))
    with TestClient(app) as client:
        worker = client.post("/api/workers", json={"display_name": "Fictional tester", "language": lang}).json()
        payload = {"lang": lang, "worker_id": worker["id"], "cloud_consent": True}
        result = client.post("/api/visit/start", json={**payload, "transcript": report}).json()
        assert result["provider"]["fell_back"] is (not hosted)
        assert result["next"]["path"] == "illness_reported" and result["next"]["readback_token"] is None

        def turn(text, expecting):
            response = client.post("/api/visit/turn", json={**payload, "transcript": text,
                                   "visit": result["visit"], "expecting": expecting})
            assert response.status_code == 200, response.text
            return response.json()

        unsigned = Visit.model_validate(result["visit"])
        legacy_token = app.state.confirmations.readback_token(unsigned)
        forged = turn(yes, {"kind": "confirm", "readback": legacy_token})
        assert forged["next"]["path"] == "illness_reported" and not forged["visit"]["confirmation_token"]
        legacy_confirmed = app.state.confirmations.confirm(unsigned, datetime.now(timezone.utc))
        assert client.put(f"/api/visits/{unsigned.id}", json=legacy_confirmed.record_data()).status_code == 422
        correction = {"en": "Actually I visited 13 houses", "hi": "नहीं, 13 घर गई", "bn": "না, বাড়ি 13টা ছিল"}[lang]
        age = {"en": "Seven years", "hi": "सात साल", "bn": "সাত বছর"}[lang]
        for field, text in [("illness_reported", yes), ("person_name", name), ("symptoms", symptom),
                            ("duration_days", duration), ("referred", yes), ("referred_to", facility), ("age_years", age)]:
            path = result["next"]["path"]
            assert path and path.split("/")[-1] == field
            assert result["next"]["readback_token"] is None
            result = turn(text, {"kind": "answer", "path": path})
        original_token = result["next"]["readback_token"]
        assert original_token and result["visit"]["entries"][0]["duration_days"]["value"] == "2 months"
        assert result["visit"]["entries"][0]["referred_to"]["value"] == "PHC"
        result = turn(correction, {"kind": "confirm", "readback": original_token})
        assert result["visit"]["households_visited"]["value"] == 13
        assert turn(yes, {"kind": "confirm", "readback": original_token})["next"]["kind"] == "readback"
        result = turn(yes, {"kind": "confirm", "readback": result["next"]["readback_token"]})
        assert result["next"]["kind"] == "ready_to_save"
        url = f"/api/visits/{result['visit']['id']}"
        assert client.put(url, json=result["visit"]).json()["created"]
        assert not client.put(url, json=result["visit"]).json()["created"]


def test_gateway_outage_quota_bad_output_and_recovery(settings):
    outcomes = iter(["network", "quota", "invalid", "ok"])

    def gateway(request):
        if request.method == "GET":
            return httpx.Response(200, json={"configured": True, "service": "bolo-gemma-gateway", "model": MODEL})
        outcome = next(outcomes)
        if outcome == "network":
            raise httpx.ConnectError("test DNS failure")
        if outcome == "quota":
            return httpx.Response(429, headers={"retry-after": "70"})
        if outcome == "invalid":
            return httpx.Response(200, json={"model": MODEL, "result": "malformed"})
        return httpx.Response(200, json={"model": MODEL, "result": draft("fabricated village")})

    app, cloud = app_with_cloud(settings, httpx.MockTransport(gateway))
    with TestClient(app) as client:
        payload = {"lang": "en", "worker_id": "fictional", "transcript": BODY["transcript"], "cloud_consent": True}
        for reason in ("cloud extraction unavailable", "cloud extraction unavailable", "invalid model output"):
            fallback = client.post("/api/visit/start", json=payload).json()
            assert fallback["provider"] == {"extraction": "rules", "fell_back": True}
            assert fallback["transcript"] == BODY["transcript"]
            assert fallback["inference"]["fallback_reason"] == reason
            assert client.get("/api/health/extraction").json()["state"] == "unavailable"
            assert not client.post("/api/visit/start", json=payload).json()["inference"]["request_sent"]
            cloud._retry_at = 0
        recovered = client.post("/api/visit/start", json=payload).json()
        assert recovered["provider"]["extraction"] == f"cloud-gemma:{MODEL}"
        assert recovered["visit"]["village"]["status"] != "confirmed"
        assert client.get("/api/health/extraction").json()["state"] == "available"


def test_gateway_retries_after_cooldown_expires(settings):
    outcomes = iter([httpx.Response(503, headers={"Retry-After": "1"}), generated(draft())])
    gateway = create_gateway(api_key=FAKE_KEY, transport=httpx.MockTransport(lambda _: next(outcomes)))
    app, _ = app_with_cloud(settings, httpx.ASGITransport(app=gateway))
    payload = {"lang": "en", "worker_id": "fictional", "transcript": BODY["transcript"], "cloud_consent": True}

    with TestClient(app) as client:
        failed = client.post("/api/visit/start", json=payload).json()
        assert failed["provider"] == {"extraction": "rules", "fell_back": True}
        assert failed["inference"]["reached_gateway"]
        cooldown = client.post("/api/visit/start", json=payload).json()
        assert not cooldown["inference"]["request_sent"]

        time.sleep(1.05)

        assert client.get("/api/health/extraction").json()["state"] == "retry_ready"
        recovered = client.post("/api/visit/start", json=payload).json()
        assert recovered["provider"] == {"extraction": f"cloud-gemma:{MODEL}", "fell_back": False}
        assert recovered["inference"]["schema_validation"] == "ok"


def test_nonblocking_cold_start_and_provider_timeout(settings, monkeypatch):
    from app.providers import extract_cloud

    monkeypatch.setattr(extract_cloud, "DEADLINE", 0.05)

    async def gateway(request):
        await asyncio.sleep(0.2)
        return httpx.Response(200, json={"configured": True, "service": "bolo-gemma-gateway", "model": MODEL})

    app, _ = app_with_cloud(settings, httpx.MockTransport(gateway))
    with TestClient(app) as client:
        assert client.get("/api/capabilities").json()["extraction"]["cloud"] == "connecting"
        assert client.get("/api/health").status_code == 200
        payload = {"lang": "en", "worker_id": "fictional", "transcript": BODY["transcript"], "cloud_consent": True}
        result = client.post("/api/visit/start", json=payload).json()
        assert result["provider"] == {"extraction": "rules", "fell_back": True}
        assert result["inference"]["request_sent"] and not result["inference"]["reached_gateway"]
        assert client.get("/api/health/extraction").json()["state"] == "unavailable"


def test_followup_sends_only_relative_field_paths_and_latest_utterance(settings, en):
    from app.schemas import Entry, Field, Visit

    def gateway(request):
        body = json.loads(request.content)
        assert body == {"fictional": True, "language": "en", "transcript": "The name is Lila",
                        "turn": {"entries": ["sick_referral"], "kind": "answer", "path": "entries/0/patient_name"}}
        return httpx.Response(200, json={"model": MODEL, "result": {"intent": "answer", "ops": [
            {"op": "set", "path": "entries/0/patient_name", "value": "Lila", "evidence": "Lila"}]}})

    cloud = CloudGemmaExtractor("https://test.invalid", httpx.MockTransport(gateway))
    visit = Visit(id="hidden-visit-id", worker_id="hidden-worker-id", language="en",
                  transcript=["Hidden transcript"], entries=[Entry(id="hidden-entry-id", type="sick_referral",
                  person_name=Field(value="Hidden contact name"))])
    expecting = {"kind": "answer", "path": "entries/hidden-entry-id/patient_name", "readback": "hidden-signed-token"}
    turn = asyncio.run(cloud.interpret(visit, "The name is Lila", expecting, en))
    assert turn.ops[0].path == expecting["path"]


def test_native_resolution_and_reject_insecure_gateway(settings):
    on = settings.model_copy(update={"cloud_gemma_gateway_url": "https://test.invalid", "gemma_enabled": True})
    assert isinstance(resolve(on).extraction_live, OllamaExtractor)
    judge = on.model_copy(update={"extraction_provider": "judge", "gemma_enabled": False})
    assert isinstance(resolve(judge).extraction_live, CloudGemmaExtractor)
    assert resolve(judge.model_copy(update={"cloud_gemma_gateway_url": None})).extraction_live is None
    for url in ("http://test.invalid", "https://user:pass@test.invalid", "https://test.invalid/path",
                "https://test.invalid/?redirect=host", "https://test.invalid/#fragment"):
        cloud = CloudGemmaExtractor(url)
        assert not asyncio.run(cloud.available())
        assert asyncio.run(cloud.status())["state"] == "configuration"
    assert retry_after("invalid", 15) == 15
