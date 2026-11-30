import json

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.extract_ollama import OllamaExtractor
from app.schemas import Entry, Visit
from tests.api.test_speech_output import FakeTTS, make_client

REPORT = "I visited five households in Siliguri. I made five home visits."
READBACK = "You visited 5 houses in Siliguri. You reported that nobody was sick. Is everything correct?"
WORKER = "demo-asha-1"


def start(client, transcript=REPORT):
    response = client.post("/api/visit/start", json={"lang": "en", "worker_id": WORKER, "transcript": transcript})
    assert response.status_code == 200
    return response.json()


def answer(client, visit, token, text="Yes"):
    return client.post("/api/visit/turn", json={
        "lang": "en", "visit": visit, "transcript": text,
        "expecting": {"kind": "confirm", "readback": token},
    }).json()


def no_illness(client, visit):
    return client.post("/api/visit/turn", json={"lang": "en", "visit": visit, "transcript": "No",
                       "expecting": {"kind": "answer", "path": "illness_reported"}}).json()


def test_count_only_gemma_rows_are_removed_before_speech_and_confirmation(make_client):
    draft = {
        "village": {"value": "Siliguri", "evidence": "Siliguri", "confidence": 1},
        "households_visited": {"value": 5, "evidence": "five households", "confidence": 1},
        "entries": [{"type": "home_visit", "person_name": {}, "relation": {}} for _ in range(5)],
    }

    def dispatch(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:latest"}]})
        if request.url.path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        return httpx.Response(200, json={"message": {"content": json.dumps(draft)}})

    tts = FakeTTS()
    client = make_client(tts)
    client.app.state.providers.extraction_live = OllamaExtractor(
        "http://ollama:11434", "gemma4:latest", transport=httpx.MockTransport(dispatch)
    )
    result = start(client)
    assert result["visit"]["entries"] == []
    assert result["next"]["path"] == "illness_reported"
    question = result["next"]["text"]
    result = no_illness(client, result["visit"])
    assert result["next"]["kind"] == "readback"
    assert result["next"]["text"] == READBACK
    assert client.get(result["next"]["audio_url"]).status_code == 200
    assert tts.calls == [(question, "en"), (READBACK, "en")]
    assert client.put(f"/api/visits/{result['visit']['id']}", json=result["visit"]).status_code == 422


def test_a_legacy_draft_needs_fresh_confirmation_and_saved_record_reopens(settings, tmp_path):
    settings = settings.model_copy(update={"database_url": f"sqlite:///{tmp_path / 'readback.db'}"})
    with TestClient(create_app(settings)) as client:
        draft = Visit.model_validate(start(client)["visit"])
        draft.entries = [Entry(type="home_visit") for _ in range(5)]
        legacy_token = client.app.state.confirmations.readback_token(draft)
        fresh = answer(client, draft.model_dump(mode="json"), legacy_token)
        assert fresh["next"]["path"] == "illness_reported"
        fresh = no_illness(client, fresh["visit"])
        assert fresh["next"]["kind"] == "readback"
        assert fresh["next"]["text"] == READBACK and fresh["visit"]["entries"] == []
        assert fresh["visit"]["confirmed_at"] is None
        corrected = answer(client, fresh["visit"], fresh["next"]["readback_token"], "No, I visited six houses.")
        assert corrected["next"]["kind"] == "readback"
        assert corrected["next"]["text"] == READBACK.replace("5 houses", "6 houses")
        stale = answer(client, corrected["visit"], fresh["next"]["readback_token"])
        assert stale["next"]["kind"] == "readback"
        confirmed = answer(client, stale["visit"], stale["next"]["readback_token"])
        assert confirmed["next"]["kind"] == "ready_to_save"
        url = f"/api/visits/{confirmed['visit']['id']}"
        assert client.put(url, json=confirmed["visit"]).json()["created"] is True
        assert client.put(url, json=confirmed["visit"]).json()["created"] is False
    with TestClient(create_app(settings)) as client:
        rows = client.get(f"/api/visits?worker_id={WORKER}").json()
        assert len(rows) == 1 and rows[0]["visit"] == confirmed["visit"]
