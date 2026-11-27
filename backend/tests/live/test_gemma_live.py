"""REAL Gemma 4 inference through the actual FastAPI application (not mocked).

Skipped unless BOLO_LIVE_OLLAMA=1 and Ollama is serving the model, e.g.:
    BOLO_LIVE_OLLAMA=1 backend/.venv/bin/pytest backend/tests/live -v
Override the endpoint/model with OLLAMA_BASE_URL / GEMMA_MODEL. A step that silently falls back to rules FAILS here.
"""
import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.lang.normalize import contains
from app.lang.packs import load_pack
from app.main import create_app

pytestmark = pytest.mark.skipif(os.environ.get("BOLO_LIVE_OLLAMA") != "1", reason="set BOLO_LIVE_OLLAMA=1 to run real Gemma 4 inference")
BASE_URL = os.environ.get("LIVE_OLLAMA_BASE_URL", "http://localhost:11434")
MODEL = os.environ.get("LIVE_GEMMA_MODEL", "gemma4:latest")


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    s = Settings(database_url=f"sqlite:///{tmp_path_factory.mktemp('live')}/live.db", static_dir="/nonexistent",
                 gemma_enabled=True, ollama_url=BASE_URL, ollama_model=MODEL, gemma_timeout_s=60)
    c = TestClient(create_app(s))
    health = c.get("/api/health/extraction").json()
    assert health["live"], f"Gemma not usable: {health}"
    return c


def gemma_step(r, model=MODEL):
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["provider"] == {"extraction": f"ollama:{model}", "fell_back": False}, body["provider"]
    return body


def confirmed_evidence_is_real(visit, pack):
    said = " ".join(visit["transcript"])
    fields = [visit["village"], visit["households_visited"]] + [e[f] for e in visit["entries"] for f in e if isinstance(e[f], dict)]
    for f in fields:
        if f["status"] == "confirmed" and f["source"] == "extracted":
            assert f["evidence"] and contains(said, f["evidence"], pack), f"confirmed value without real evidence: {f}"


def run_visit(client, lang, worker, transcript, answers, correction, corrected, confirm):
    pack = load_pack(lang)
    body = gemma_step(client.post("/api/visit/start", json={"lang": lang, "worker_id": worker, "transcript": transcript}))
    confirmed_evidence_is_real(body["visit"], pack)
    asked = []
    while body["next"]["kind"] in ("ask", "repeat"):          # one question at a time, answered by Gemma
        path = body["next"]["path"]
        field = path.split("/")[-1]
        assert field in answers, f"unexpected question for {path}: {body['next']['text']}"
        asked.append(field)
        body = gemma_step(client.post("/api/visit/turn", json={"lang": lang, "visit": body["visit"], "transcript": answers[field],
                                                               "expecting": {"kind": "answer", "path": path, "attempt": len(asked) - 1}}))
        assert body["intent"] == "answer", body["intent"]
        assert body["visit"]["history"][-1]["source"] == "clarified"
        assert len(asked) <= 4, "clarification did not converge"
    assert body["next"]["kind"] == "readback", body["next"]
    body = gemma_step(client.post("/api/visit/turn", json={"lang": lang, "visit": body["visit"], "transcript": correction,
                                                           "expecting": {"kind": "confirm", "attempt": 0}}))
    assert body["intent"] == "correct", body
    path, value = corrected
    target = body["visit"][path] if "/" not in path else None
    assert target is not None and target["value"] == value and target["source"] == "corrected", target
    assert body["visit"]["history"][-1]["path"] == path and body["visit"]["history"][-1]["new"] == value
    assert str(value) in body["next"]["text"]                 # the read-back says the corrected value
    body = gemma_step(client.post("/api/visit/turn", json={"lang": lang, "visit": body["visit"], "transcript": confirm,
                                                           "expecting": {"kind": "confirm", "attempt": 0}}))
    assert body["next"]["kind"] == "ready_to_save"
    visit = body["visit"]
    unconfirmed = client.put(f"/api/visits/{visit['id']}", json=visit)
    assert unconfirmed.status_code == 422                     # nothing is saved without the worker's confirmation stamp
    visit["confirmed_at"] = datetime.now(timezone.utc).isoformat()
    saved = client.put(f"/api/visits/{visit['id']}", json=visit)
    assert saved.status_code == 200 and saved.json()["created"] is True
    assert visit["id"] in {v["visit"]["id"] for v in client.get("/api/visits").json()}
    return asked, saved.json()


def test_health_reports_the_real_model(client):
    h = client.get("/api/health/extraction").json()
    assert h["reachable"] and h["model_installed"] and h["model"] == MODEL


def test_hindi_visit_end_to_end_with_real_gemma(client):
    asked, saved = run_visit(
        client, "hi", "demo-asha-1",
        "आज सीतापुर में आठ घर गई। गीता की बेटी को दो दिन से दस्त है, सी एच सी भेजा।",
        answers={"age_years": "सात साल", "households_visited": "आठ घर", "village": "सीतापुर"},
        correction="नहीं, घर नौ थे", corrected=("households_visited", 9), confirm="हाँ, सही है")
    assert "age_years" in asked
    sick = next(e for e in saved["visit"]["entries"] if e["type"] == "sick_referral")
    assert sick["person_name"]["value"] == "गीता" and sick["relation"]["value"] == "daughter"
    assert sick["referred_to"]["value"] == "CHC" and sick["age_years"]["value"] == 7 and saved["is_complete"]


def test_bengali_visit_end_to_end_with_real_gemma(client):
    asked, saved = run_visit(
        client, "bn", "demo-asha-3",
        "আজ লক্ষ্মীপুরে আটটা বাড়ি গেলাম। গীতার মেয়ের দুই দিন ধরে পেট খারাপ, সি এইচ সি-তে পাঠিয়েছি।",
        answers={"age_years": "সাত বছর", "households_visited": "আটটা বাড়ি", "village": "লক্ষ্মীপুর"},
        correction="না, বাড়ি নয়টা ছিল", corrected=("households_visited", 9), confirm="হ্যাঁ, ঠিক আছে")
    assert "age_years" in asked
    sick = next(e for e in saved["visit"]["entries"] if e["type"] == "sick_referral")
    assert sick["person_name"]["value"] == "গীতা" and sick["relation"]["value"] == "daughter"
    assert sick["referred_to"]["value"] == "CHC" and sick["age_years"]["value"] == 7 and saved["is_complete"]


def test_missing_information_stays_unknown_with_real_gemma(client):
    body = gemma_step(client.post("/api/visit/start", json={"lang": "bn", "worker_id": "demo-asha-3",
                                                            "transcript": "আজ দুটো বাচ্চার হামের টিকা বাকি।"}))
    v = body["visit"]
    assert v["village"]["status"] != "confirmed" and v["households_visited"]["status"] != "confirmed"
    due = next(e for e in v["entries"] if e["type"] == "vaccine_due")
    assert due["vaccine"]["value"] == "measles" and due["count"]["value"] == 2 and due["count"]["status"] == "confirmed"
    assert body["next"]["kind"] == "ask" and body["next"]["path"] in ("village", "households_visited")


def test_dont_know_keeps_the_field_unknown_with_real_gemma(client):
    body = gemma_step(client.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1",
                                  "transcript": "आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।"}))
    assert body["next"]["path"].endswith("age_years")
    body = gemma_step(client.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "transcript": "पता नहीं",
                                  "expecting": {"kind": "answer", "path": body["next"]["path"], "attempt": 0}}))
    assert body["intent"] == "dont_know" and body["next"]["kind"] == "readback" and "उम्र पता नहीं" in body["next"]["text"]
    sick = next(e for e in body["visit"]["entries"] if e["type"] == "sick_referral")
    assert sick["age_years"]["value"] is None and sick["age_years"]["status"] == "missing"
