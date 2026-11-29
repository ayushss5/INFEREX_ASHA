"""REAL Gemma 4 inference through the actual FastAPI application (not mocked).

Skipped unless BOLO_LIVE_OLLAMA=1 and Ollama is serving the model, e.g.:
    BOLO_LIVE_OLLAMA=1 backend/.venv/bin/pytest backend/tests/live -v
Every step that should use Gemma must carry an inference record showing the model was reached, inference
completed and its output passed schema validation; a step that silently fell back to rules FAILS here.
Synthetic demo content only.
"""
import os

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.lang.normalize import contains
from app.lang.packs import load_pack
from app.main import create_app

pytestmark = pytest.mark.skipif(os.environ.get("BOLO_LIVE_OLLAMA") != "1", reason="set BOLO_LIVE_OLLAMA=1 to run real Gemma 4 inference")
BASE_URL = os.environ.get("LIVE_OLLAMA_BASE_URL", "http://localhost:11434")
MODEL = os.environ.get("LIVE_GEMMA_MODEL", "gemma4:latest")
RECORDS: list[dict] = []   # every inference record seen, for the latency summary


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    s = Settings(database_url=f"sqlite:///{tmp_path_factory.mktemp('live')}/live.db", static_dir="/nonexistent",
                 gemma_enabled=True, ollama_url=BASE_URL, ollama_model=MODEL, gemma_timeout_s=60)
    c = TestClient(create_app(s))
    health = c.get("/api/health/extraction").json()
    assert health["live"], f"Gemma not usable: {health}"
    yield c
    gemma = [r for r in RECORDS if r["engine"] == "gemma"]
    if gemma:
        print(f"\n[live] {len(gemma)} real Gemma calls: mean {sum(r['duration_ms'] for r in gemma) / len(gemma):.0f} ms "
              f"(model time {sum(r['model_duration_ms'] or 0 for r in gemma) / len(gemma):.0f} ms)")


def _ok(r):
    assert r.status_code == 200, r.text
    body = r.json()
    if body["inference"]:
        RECORDS.append(body["inference"])
    return body


def gemma_step(r):
    """A step that must have been decided by real Gemma 4 inference."""
    body = _ok(r)
    rec = body["inference"]
    assert body["provider"] == {"extraction": f"ollama:{MODEL}", "fell_back": False}, body["provider"]
    assert (rec["engine"], rec["model"], rec["reached_ollama"], rec["inference_completed"], rec["schema_validation"],
            rec["fallback"]) == ("gemma", MODEL, True, True, "ok", False), rec
    return body


def local_step(r):
    """A plain yes / no / don't-know: decided by deterministic rules even in live mode, and labelled as such."""
    body = _ok(r)
    rec = body["inference"]
    assert (rec["engine"], rec["reached_ollama"], rec["fallback"]) == ("deterministic-yes-no", False, False), rec
    assert body["provider"]["extraction"] == "deterministic-yes-no"
    return body


def age_step(r):
    body = _ok(r)
    assert body["provider"] == {"extraction": "deterministic-age", "fell_back": False}
    assert body["inference"] is None
    return body


def correction_step(r):
    """A one-number correction at the read-back ("नहीं, घर नौ थे") is decided from her words, not by the model (29 Nov
    2026: Gemma intermittently wrote the houses into the patient's "count")."""
    body = _ok(r)
    assert body["provider"] == {"extraction": "deterministic-correction", "fell_back": False}
    assert body["inference"] is None
    return body


def start(client, lang, worker, transcript):
    return gemma_step(client.post("/api/visit/start", json={"lang": lang, "worker_id": worker, "transcript": transcript}))


def turn(client, lang, body, utterance, expecting):
    return client.post("/api/visit/turn", json={"lang": lang, "visit": body["visit"], "transcript": utterance, "expecting": expecting})


def confirmed_evidence_is_real(visit, pack):
    said = " ".join(visit["transcript"])
    fields = [visit["village"], visit["households_visited"]] + [e[f] for e in visit["entries"] for f in e if isinstance(e[f], dict)]
    for f in fields:
        if f["status"] == "confirmed" and f["source"] == "extracted":
            assert f["evidence"] and contains(said, f["evidence"], pack), f"confirmed value without real evidence: {f}"


def sick(visit):
    return next(e for e in visit["entries"] if e["type"] == "sick_referral")


def save(client, body):
    visit = body["visit"]
    assert visit["confirmed_at"] and visit["confirmation_token"]              # stamped by the server with ready_to_save
    forged = {**visit, "confirmation_token": None}
    assert client.put(f"/api/visits/{visit['id']}", json=forged).status_code == 422   # a stamp alone does not save
    saved = client.put(f"/api/visits/{visit['id']}", json=visit)
    assert saved.status_code == 200 and saved.json()["created"] is True
    assert visit["id"] in {v["visit"]["id"] for v in client.get("/api/visits").json()}
    return saved.json()


def run_visit(client, lang, worker, transcript, answers, correction, corrected, confirm):
    pack = load_pack(lang)
    body = start(client, lang, worker, transcript)
    confirmed_evidence_is_real(body["visit"], pack)
    asked = []
    while body["next"]["kind"] in ("ask", "repeat"):          # one question at a time, answered through Gemma
        path = body["next"]["path"]
        field = path.split("/")[-1]
        assert field in answers, f"unexpected question for {path}: {body['next']['text']}"
        asked.append(field)
        check = age_step if field == "age_years" else gemma_step
        body = check(turn(client, lang, body, answers[field], {"kind": "answer", "path": path, "attempt": len(asked) - 1}))
        assert body["intent"] == "answer" and body["visit"]["history"][-1]["source"] == "clarified"
        assert len(asked) <= 4, "clarification did not converge"
    assert body["next"]["kind"] == "readback", body["next"]
    before = body["visit"]
    body = correction_step(turn(client, lang, body, correction, confirm_after(body)))
    assert body["intent"] == "correct", body
    path, value = corrected
    after = body["visit"]
    assert after[path]["value"] == value and after[path]["source"] == "corrected", after[path]
    assert after["history"][-1]["path"] == path and after["history"][-1]["new"] == value
    assert str(value) in body["next"]["text"]                 # the read-back says the corrected value
    # every other field is unchanged by the correction
    assert after["village"] == before["village"]
    assert [{k: v for k, v in e.items()} for e in after["entries"]] == before["entries"]
    body = local_step(turn(client, lang, body, confirm, confirm_after(body)))
    assert body["next"]["kind"] == "ready_to_save"
    return asked, save(client, body)


def confirm_after(body):
    """What the browser expects after a read-back: a yes or a correction, with the server's read-back token."""
    return {"kind": "confirm", "attempt": 0, "readback": body["next"]["readback_token"]}


def test_health_reports_the_real_model(client):
    h = client.get("/api/health/extraction").json()
    assert h["reachable"] and h["model_installed"] and h["model"] == MODEL


# --- Tests 2 + 4 + 6: missing field -> clarification -> correction -> confirm -> save, both languages ---

def test_hindi_visit_end_to_end_with_real_gemma(client):
    asked, saved = run_visit(
        client, "hi", "demo-asha-1",
        "आज सीतापुर में आठ घर गई। गीता की बेटी को दो दिन से दस्त है, सी एच सी भेजा।",
        answers={"age_years": "सात साल", "households_visited": "आठ घर", "village": "सीतापुर"},
        correction="नहीं, घर नौ थे", corrected=("households_visited", 9), confirm="हाँ, सही है")
    assert "age_years" in asked
    s = sick(saved["visit"])
    assert s["person_name"]["value"] == "गीता" and s["relation"]["value"] == "daughter"
    assert s["referred_to"]["value"] == "CHC" and s["age_years"]["value"] == 7 and saved["is_complete"]


def test_bengali_visit_end_to_end_with_real_gemma(client):
    asked, saved = run_visit(
        client, "bn", "demo-asha-3",
        "আজ লক্ষ্মীপুরে আটটা বাড়ি গেলাম। গীতার মেয়ের দুই দিন ধরে পেট খারাপ, সি এইচ সি-তে পাঠিয়েছি।",
        answers={"age_years": "সাত বছর", "households_visited": "আটটা বাড়ি", "village": "লক্ষ্মীপুর"},
        correction="না, বাড়ি নয়টা ছিল", corrected=("households_visited", 9), confirm="হ্যাঁ, ঠিক আছে")
    assert "age_years" in asked
    s = sick(saved["visit"])
    assert s["person_name"]["value"] == "গীতা" and s["relation"]["value"] == "daughter"
    assert s["referred_to"]["value"] == "CHC" and s["age_years"]["value"] == 7 and saved["is_complete"]


# --- Test 1: complete information -> no clarification ---

@pytest.mark.parametrize("lang,transcript", [
    ("hi", "आज सीतापुर में आठ घर गई। गीता की बेटी को दो दिन से दस्त है, उसकी उम्र सात साल है, सी एच सी भेजा।"),
    ("bn", "আজ লক্ষ্মীপুরে আটটা বাড়ি গেলাম। গীতার মেয়ের দুই দিন ধরে পেট খারাপ, ওর বয়স সাত বছর, সি এইচ সি-তে পাঠিয়েছি।"),
])
def test_complete_information_needs_no_clarification(client, lang, transcript):
    body = start(client, lang, "demo-asha-1", transcript)
    confirmed_evidence_is_real(body["visit"], load_pack(lang))
    assert body["next"]["kind"] == "readback", body["next"]
    assert body["inference"]["fields"]["needs_check"] == 0 and body["inference"]["fields"]["missing"] == 0
    assert sick(body["visit"])["age_years"]["value"] == 7


# --- Test 2: missing information is asked about, never invented ---

@pytest.mark.parametrize("lang,transcript", [("bn", "আজ দুটো বাচ্চার হামের টিকা বাকি।"), ("hi", "आज दो बच्चों का खसरे का टीका बाकी है।")])
def test_missing_information_stays_unknown_and_is_asked(client, lang, transcript):
    v = (body := start(client, lang, "demo-asha-3", transcript))["visit"]
    assert v["village"]["status"] != "confirmed" and v["households_visited"]["status"] != "confirmed"
    due = next(e for e in v["entries"] if e["type"] == "vaccine_due")
    assert due["vaccine"]["value"] == "measles" and due["count"]["value"] == 2 and due["count"]["status"] == "confirmed"
    assert body["next"]["kind"] == "ask" and body["next"]["path"] in ("village", "households_visited")


# --- Test 3: ambiguous information is not silently resolved ---

@pytest.mark.parametrize("lang,transcript,answer", [
    ("hi", "आज रामपुर में दस-बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, उसकी उम्र सात साल है, पी एच सी भेजा।", "बारह घर"),
    ("bn", "আজ সোনারপুরে দশ-বারোটা বাড়ি গেলাম। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, ওর বয়স সাত বছর, পি এইচ সি-তে পাঠিয়েছি।", "বারোটা বাড়ি"),
])
def test_ambiguous_count_is_asked_not_guessed(client, lang, transcript, answer):
    body = start(client, lang, "demo-asha-1", transcript)
    assert body["visit"]["households_visited"]["status"] != "confirmed", body["visit"]["households_visited"]
    assert body["next"]["kind"] == "ask" and body["next"]["path"] == "households_visited", body["next"]
    body = gemma_step(turn(client, lang, body, answer, {"kind": "answer", "path": "households_visited", "attempt": 0}))
    assert body["visit"]["households_visited"]["value"] == 12 and body["visit"]["households_visited"]["status"] == "confirmed"


def test_ambiguous_answer_is_asked_again(client):
    body = start(client, "hi", "demo-asha-1", "आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।")
    path = body["next"]["path"]
    assert path.endswith("age_years")
    body = gemma_step(turn(client, "hi", body, "शायद सात या आठ साल", {"kind": "answer", "path": path, "attempt": 0}))
    assert sick(body["visit"])["age_years"]["status"] != "confirmed"
    assert body["next"]["kind"] == "repeat" and body["next"]["path"] == path


# --- Test 5: unknown information is kept as unknown ---

@pytest.mark.parametrize("lang,transcript,unknown_words", [
    ("hi", "आज सीतापुर में आठ घर गई। गीता की बेटी को दो दिन से दस्त है, उसकी उम्र मुझे नहीं पता, सी एच सी भेजा।", "उम्र पता नहीं"),
    ("bn", "আজ লক্ষ্মীপুরে আটটা বাড়ি গেলাম। গীতার মেয়ের দুই দিন ধরে পেট খারাপ, ওর বয়স আমি জানি না, সি এইচ সি-তে পাঠিয়েছি।", "বয়স জানা নেই"),
])
def test_stated_unknown_is_kept_unknown_and_not_asked(client, lang, transcript, unknown_words):
    body = start(client, lang, "demo-asha-1", transcript)
    age = sick(body["visit"])["age_years"]
    assert age["value"] is None and age["source"] == "said_unknown", age
    assert body["next"]["kind"] == "readback" and unknown_words in body["next"]["text"]


def test_dont_know_answer_keeps_the_field_unknown(client):
    body = start(client, "hi", "demo-asha-1", "आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।")
    assert body["next"]["path"].endswith("age_years")
    body = local_step(turn(client, "hi", body, "पता नहीं", {"kind": "answer", "path": body["next"]["path"], "attempt": 0}))
    assert body["intent"] == "dont_know" and body["next"]["kind"] == "readback" and "उम्र पता नहीं" in body["next"]["text"]
    age = sick(body["visit"])["age_years"]
    assert age["value"] is None and age["status"] == "missing"


# --- A hedged value is asked again: Gemma rates it unsure, and the app's own hedge check flags it too ---

@pytest.mark.parametrize("lang,transcript,answer", [
    ("hi", "आज रामपुर में शायद बारह घर गई, ठीक से याद नहीं। रमेश जी के बेटे को तीन दिन से बुखार है, उसकी उम्र सात साल है, पी एच सी भेजा।", "बारह घर"),
    ("bn", "আজ সোনারপুরে মনে হয় বারোটা বাড়ি গেলাম, ঠিক মনে নেই। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, ওর বয়স সাত বছর, পি এইচ সি-তে পাঠিয়েছি।", "বারোটা বাড়ি"),
])
def test_hedged_value_is_asked_because_gemma_is_unsure(client, lang, transcript, answer):
    body = start(client, lang, "demo-asha-1", transcript)
    houses = body["visit"]["households_visited"]
    # Gemma must not assert the hedged count: either it gives 12 with confidence < 0.7, or it declines (null).
    # (the app's hedge check also keeps it unconfirmed; the confidence assertion is about Gemma itself)
    assert houses["status"] != "confirmed", houses
    assert (houses["value"] == 12 and houses["confidence"] < 0.7) or houses["value"] is None, houses
    assert body["next"]["kind"] == "ask" and body["next"]["path"] == "households_visited", body["next"]
    body = gemma_step(turn(client, lang, body, answer, {"kind": "answer", "path": "households_visited", "attempt": 0}))
    assert body["visit"]["households_visited"]["status"] == "confirmed"


# --- Who is sick is asked about, never assumed or invented (real Gemma) ---

def test_a_patient_named_as_the_subject_of_the_illness_is_not_asked_about(client):
    # "सीता को तीन दिन से बुखार है" says that Sita is ill (changed 29 Nov 2026: this used to ask who was ill)
    body = start(client, "hi", "demo-asha-1", "आज रामपुर में बारह घर गई। सीता को तीन दिन से बुखार है, पी एच सी भेजा।")
    entry = sick(body["visit"])
    assert (entry["person_name"]["value"], entry["relation"]["value"], entry["relation"]["status"]) == (
        "सीता", "self", "confirmed"), entry
    assert body["next"]["text"] == "सीता की उम्र कितनी है?", body["next"]


def test_a_named_household_is_asked_about_not_assumed(client):
    # "fever in Sita's house" does not say who is ill: the app asks, and a short answer settles it without the model
    body = start(client, "hi", "demo-asha-1", "आज रामपुर में बारह घर गई। सीता के घर में तीन दिन से बुखार है, पी एच सी भेजा।")
    entry = sick(body["visit"])
    assert not (entry["relation"]["value"] == "self" and entry["relation"]["status"] == "confirmed"), entry["relation"]
    path = body["next"]["path"]
    assert path in (f"entries/{entry['id']}/relation", f"entries/{entry['id']}/person_name"), body["next"]
    if path.endswith("/relation"):
        assert body["next"]["text"] == "क्या बीमार सीता खुद हैं, या उनके परिवार का कोई और? कोई और हो, तो सीता से उनका क्या रिश्ता है?"
        reply = "सीता खुद"
    else:
        assert body["next"]["text"] == "बीमार व्यक्ति का नाम क्या है?"
        reply = "सीता"
    body = _ok(turn(client, "hi", body, reply, {"kind": "answer", "path": path, "attempt": 0}))
    assert body["provider"] == {"extraction": "deterministic-identity", "fell_back": False}
    assert body["inference"] is None
    rel = sick(body["visit"])["relation"]
    assert (rel["value"], rel["status"]) == ("self", "confirmed"), rel
    assert body["next"]["text"] == "सीता की उम्र कितनी है?", body["next"]


def test_english_contextual_spelling_and_age_correction(client):
    transcript = ("I visited one house today in Newtown. His name is Priyanchu Saha. "
                  "He has severe Dengu and he is of the age 20 years old.")
    body = start(client, "en", "demo-asha-1", transcript)
    entry = sick(body["visit"])
    duration = f"entries/{entry['id']}/duration_days"   # asked before the referral since 29 Nov 2026
    referral = f"entries/{entry['id']}/referred"
    assert (entry["relation"]["value"], entry["relation"]["status"]) == ("self", "confirmed")
    assert entry["age_years"]["value"] == 20 and body["next"]["path"] == duration
    body = _ok(turn(client, "en", body, "Priyanshu saha", {"kind": "answer", "path": duration}))
    assert body["next"]["kind"] == "identity_check"
    body = _ok(turn(client, "en", body, "Yes", {"kind": "identity", "path": body["next"]["path"],
                                                 "candidate": body["next"]["candidate"]}))
    assert sick(body["visit"])["person_name"]["value"] == "Priyanshu saha"
    assert body["next"]["path"] == duration and not body["visit"]["confirmed_at"]
    body = _ok(turn(client, "en", body, "Two days.", {"kind": "answer", "path": duration}))
    assert body["provider"]["extraction"] == "deterministic-duration" and body["next"]["path"] == referral
    body = _ok(turn(client, "en", body, "No", {"kind": "answer", "path": referral}))
    old_confirmation = confirm_after(body)
    body = _ok(turn(client, "en", body, "Actually, he is 22, not 20.", old_confirmation))
    assert sick(body["visit"])["age_years"]["value"] == 22
    assert confirm_after(body) != old_confirmation
    body = local_step(turn(client, "en", body, "Yes", confirm_after(body)))
    save(client, body)


def test_english_relative_is_the_patient(client):
    body = start(client, "en", "demo-asha-1",
                 "I visited one house in Newtown. I visited Rahul Das. His mother has a fever.")
    entry = sick(body["visit"])
    assert entry["person_name"]["value"] == "Rahul Das"
    assert (entry["relation"]["value"], entry["relation"]["status"]) == ("mother", "confirmed")
    assert entry["symptoms"]["value"] == "fever" and body["next"]["path"].endswith("/duration_days")
    assert "Rahul Das's mother" in body["next"]["text"]


def test_a_misheard_relation_is_asked_about_not_invented(client):
    heard = "আজ সোনারোপুরে বারোটা বাড়ি গেলাম রহিম ভাইজের মেজের তিন দিন ধরে জ্বর পিএইচসিতে পাঠিয়ে যেছি"  # real IndicConformer output
    body = start(client, "bn", "demo-asha-3", heard)
    entry = sick(body["visit"])
    assert entry["relation"]["status"] != "confirmed", entry["relation"]
    assert entry["referred_to"]["status"] == "confirmed", entry["referred_to"]     # "পিএইচসিতে" is PHC
    assert body["next"]["path"] == f"entries/{entry['id']}/relation" and body["next"]["text"].startswith("অসুস্থ কি রহিম ভাইজ নিজে")
    body = gemma_step(turn(client, "bn", body, "ওঁর মেয়ে", {"kind": "answer", "path": body["next"]["path"], "attempt": 0}))
    rel = sick(body["visit"])["relation"]
    assert (rel["value"], rel["status"]) == ("daughter", "confirmed"), rel
    assert "মেয়ের" in body["next"]["text"], body["next"]          # the next question names Rahim's daughter


def test_when_she_does_not_know_who_is_sick_nothing_about_the_patient_is_asked(client):
    body = start(client, "hi", "demo-asha-1", "आज रामपुर में बारह घर गई। रमेश जी के मेजर को तीन दिन से बुखार है, पी एच सी भेजा।")
    path = body["next"]["path"]
    assert path.endswith("/relation"), body["next"]
    r = client.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "picker_value": None, "dont_know": True,
                                             "expecting": {"kind": "answer", "path": path, "attempt": 2}})
    assert r.status_code == 200, r.text
    nxt = r.json()["next"]
    assert nxt["kind"] == "readback" and "रमेश जी के परिवार के मरीज़" in nxt["text"] and "उम्र" not in nxt["text"], nxt


# --- A hedged answer to a question is asked again in its own words; a sure one is then read back (real Gemma) ---

@pytest.mark.parametrize("lang,worker,transcript,unsure,sure,prefix", [
    ("hi", "demo-asha-1", "आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।",
     "शायद सात साल", "सात साल", "ठीक-ठीक बताइए — "),
    ("bn", "demo-asha-3", "আজ সোনারপুরে বারোটা বাড়ি গেলাম। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, পি এইচ সি-তে পাঠিয়েছি।",
     "মনে হয় সাত বছর", "সাত বছর", "ঠিক করে বলুন — "),
])
def test_an_unsure_answer_is_asked_again_and_a_sure_one_is_read_back(client, lang, worker, transcript, unsure, sure, prefix):
    body = start(client, lang, worker, transcript)
    path = body["next"]["path"]
    assert path.endswith("/age_years"), body["next"]
    body = gemma_step(turn(client, lang, body, unsure, {"kind": "answer", "path": path, "attempt": 0}))
    age = sick(body["visit"])["age_years"]
    assert age["status"] != "confirmed", age
    assert body["next"]["kind"] == "repeat" and body["next"]["text"].startswith(prefix), body["next"]
    body = age_step(turn(client, lang, body, sure, {"kind": "answer", "path": path, "attempt": 1}))
    assert sick(body["visit"])["age_years"]["status"] == "confirmed" and body["next"]["kind"] == "readback", body["next"]


# --- Programme-aware visits (knowledge file: app/knowledge/programs.json), real Gemma ---

def _entry(visit, kind):
    found = [e for e in visit["entries"] if e["type"] == kind]
    assert len(found) == 1, [e["type"] for e in visit["entries"]]
    return found[0]


def _answer(client, lang, body, text):
    nxt = body["next"]
    return gemma_step(turn(client, lang, body, text, {"kind": "answer", "path": nxt["path"], "attempt": 0 if nxt["kind"] == "ask" else 1}))


def test_pregnancy_approximate_month_is_asked_and_antenatal_check_ups_follow(client):
    body = start(client, "en", "demo-asha-1", "I visited one house in Rampur. I visited a pregnant woman, Sunita. "
                                               "She is approximately five months pregnant.")
    entry = _entry(body["visit"], "pregnancy")
    assert entry["pregnancy_month"]["status"] != "confirmed"            # "approximately" is never taken as fact
    assert body["next"]["path"].endswith("/pregnancy_month")
    body = _answer(client, "en", body, "Five months.")
    assert body["next"]["path"].endswith("/anc_checkups")
    body = _answer(client, "en", body, "Two check-ups so far.")
    assert body["next"]["kind"] == "readback", body["next"]
    assert "Sunita is 5 months pregnant." in body["next"]["text"] and "need checking" not in body["next"]["text"]


def test_newborn_visit_asks_the_mother_then_birth_place_and_breastfeeding(client):
    body = start(client, "en", "demo-asha-1", "Today I visited one house in Rampur. I visited a mother who delivered a baby four days ago.")
    entry = _entry(body["visit"], "newborn")
    assert (entry["baby_age_days"]["value"], entry["baby_age_days"]["status"]) == (4, "confirmed")
    assert body["next"]["text"] == "What is the baby's mother's name?"
    body = _answer(client, "en", body, "The mother's name is Rekha.")
    asked = []
    for reply in {"delivery_place": "At the PHC.", "breastfeeding": "Yes, she is breastfeeding."}.values():
        asked.append(body["next"]["path"].split("/")[-1])
        body = _answer(client, "en", body, reply)
    assert asked == ["delivery_place", "breastfeeding"] and body["next"]["kind"] == "readback"
    assert "The baby was born in a health facility." in body["next"]["text"]


def test_child_visit_does_not_assume_immunization(client):
    body = start(client, "en", "demo-asha-1", "I visited one house in Rampur. I visited a family whose child is six months old.")
    entry = _entry(body["visit"], "child")
    assert entry["immunization_up_to_date"]["value"] is None             # never assumed
    body = _answer(client, "en", body, "The child's name is Mohan.")
    assert body["next"]["path"].endswith("/immunization_up_to_date")
    body = _answer(client, "en", body, "No, the measles one is not done yet.")
    assert body["next"]["kind"] == "readback" and "Not all vaccines due for this age are done." in body["next"]["text"]


def test_hindi_pregnancy_with_a_stated_relation(client):
    body = start(client, "hi", "demo-asha-1", "आज रामपुर में एक घर गई। रमेश जी की पत्नी को पाँच महीने का गर्भ है।")
    entry = _entry(body["visit"], "pregnancy")
    assert (entry["pregnancy_month"]["value"], entry["relation"]["value"]) == (5, "wife")
    assert body["next"]["text"] == "रमेश जी की पत्नी की अब तक कितनी प्रसव-पूर्व जाँचें (ANC) हुई हैं?"


def test_bengali_newborn_born_at_home(client):
    body = start(client, "bn", "demo-asha-3", "আজ সোনারপুরে একটা বাড়ি গেলাম। রিনার বাচ্চা সাত দিন আগে বাড়িতে হয়েছে, মায়ের দুধ খাচ্ছে।")
    entry = _entry(body["visit"], "newborn")
    assert entry["baby_age_days"]["value"] == 7 and entry["delivery_place"]["value"] == "home"
