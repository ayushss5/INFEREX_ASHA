"""End to end, with Gemma MOCKED to return what it returned in the integration test for the misheard Bengali report."""
import csv
import io
import json
from datetime import datetime, timezone

import httpx
from fastapi.testclient import TestClient

from app.api.visits import store_visit
from app.main import create_app
from app.providers.extract_ollama import OllamaExtractor
from app.schemas import Visit

HEARD = "আজ সোনারোপুরে বারোটা বাড়ি গেলাম রহিম ভাইজের মেজের তিন দিন ধরে জ্বর পিএইচসিতে পাঠিয়ে যেছি"
F = lambda v, ev, c=1.0: {"value": v, "evidence": ev, "confidence": c, "unknown": False}  # noqa: E731
NONE = {"value": None, "evidence": "", "confidence": 0.0, "unknown": False}


def gemma(relation):
    draft = {"village": F("সোনারোপুর", "সোনারোপুরে"), "households_visited": F(12, "বারোটা"), "entries": [{
        "type": "sick_referral", "person_name": F("রহিম ভাইজ", "রহিম ভাইজের"), "relation": relation, "age_years": NONE,
        "symptoms": F("জ্বর", "জ্বর"), "duration_days": F(3, "তিন দিন ধরে"), "referred_to": F("PHC", "পিএইচসিতে")}]}

    def handler(r):
        if r.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:latest"}]})
        if r.url.path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(draft, ensure_ascii=False)},
                                         "done": True, "total_duration": 1_000_000})
    return OllamaExtractor("http://ollama:11434", "gemma4:latest", transport=httpx.MockTransport(handler))


def start(settings, relation):
    c = TestClient(create_app(settings))
    c.app.state.providers.extraction_live = gemma(relation)
    return c, c.post("/api/visit/start", json={"lang": "bn", "worker_id": "demo-asha-3", "transcript": HEARD}).json()


def test_invented_nephew_is_unresolved_and_the_app_asks_who_is_sick(settings):
    _, r = start(settings, F("nephew", "মেজের", 0.7))
    rel = r["visit"]["entries"][0]["relation"]
    assert (rel["value"], rel["status"]) == (None, "missing")
    assert r["next"]["path"].endswith("/relation")
    assert r["next"]["text"] == "অসুস্থ কি রহিম ভাইজ নিজে, নাকি ওঁর পরিবারের অন্য কেউ? অন্য কেউ হলে, রহিম ভাইজ-এর সঙ্গে তাঁর সম্পর্ক কী?"
    assert "nephew" not in r["next"]["text"]


def test_an_empty_relation_is_not_taken_to_mean_rahim_is_the_patient(settings):
    _, r = start(settings, NONE)
    assert r["next"]["path"].endswith("/relation")
    assert "বয়স" not in r["next"]["text"]     # not "রহিম ভাইজ-এর বয়স কত?"


def test_the_supervisor_sees_the_unresolved_relation_in_the_export(settings):
    c, r = start(settings, F("nephew", "মেজের", 0.7))
    v = Visit(**r["visit"])
    v.confirmed_at = datetime.now(timezone.utc)
    with c.app.state.sessions() as session:
        store_visit(session, v, datetime.now(timezone.utc))
    rows = list(csv.DictReader(io.StringIO(c.get("/api/visits.csv").text.lstrip("﻿"))))
    row = next(x for x in rows if x["visit_id"] == v.id and x["entry_type"] == "sick_referral")
    assert row["relation"] == "" and row["needs_attention"] == "yes"
    assert "relation" in row["flagged_fields"].split(";")


def test_when_she_does_not_know_who_is_sick_the_app_reads_back_without_asking_about_the_patient(settings):
    c, r = start(settings, F("nephew", "মেজের", 0.7))
    assert r["next"]["path"].endswith("/relation")
    out = c.post("/api/visit/turn", json={"lang": "bn", "visit": r["visit"], "picker_value": None, "dont_know": True,
                                          "expecting": {"kind": "answer", "path": r["next"]["path"], "attempt": 2}}).json()
    assert out["next"]["kind"] == "readback"
    assert "পরিবারের রোগীর" in out["next"]["text"] and "বয়স" not in out["next"]["text"]
