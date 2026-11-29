"""The four conversation fixes (29 Nov 2026) with REAL Gemma 4 through the actual FastAPI application.

Skipped unless BOLO_LIVE_OLLAMA=1, like tests/live/test_gemma_live.py:
    BOLO_LIVE_OLLAMA=1 backend/.venv/bin/pytest backend/tests/live/test_conversation_live.py -v
Gemma reads the visit report; the short answers to the app's questions are read deterministically (the provider says
which), so each test also checks that the model was not needed for them. Fictional names only.
"""
import os

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

pytestmark = pytest.mark.skipif(os.environ.get("BOLO_LIVE_OLLAMA") != "1", reason="set BOLO_LIVE_OLLAMA=1 to run real Gemma 4 inference")
BASE_URL = os.environ.get("LIVE_OLLAMA_BASE_URL", "http://localhost:11434")
MODEL = os.environ.get("LIVE_GEMMA_MODEL", "gemma4:latest")
WORKER = {"en": "demo-asha-1", "hi": "demo-asha-1", "bn": "demo-asha-3"}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    s = Settings(database_url=f"sqlite:///{tmp_path_factory.mktemp('live')}/conversation.db", static_dir="/nonexistent",
                 gemma_enabled=True, ollama_url=BASE_URL, ollama_model=MODEL, gemma_timeout_s=90)
    c = TestClient(create_app(s))
    assert c.get("/api/health/extraction").json()["live"], "Gemma not usable"
    return c


class Talk:
    def __init__(self, client, lang, report):
        self.c, self.lang = client, lang
        r = client.post("/api/visit/start", json={"lang": lang, "worker_id": WORKER[lang], "transcript": report})
        assert r.status_code == 200, r.text
        self.body = r.json()
        inf = self.body["inference"]
        assert (inf["engine"], inf["reached_ollama"], inf["fallback"]) == ("gemma", True, False), inf   # real Gemma read it

    @property
    def next(self):
        return self.body["next"]

    def entry(self, i=0):
        return [e for e in self.body["visit"]["entries"] if e["type"] == "sick_referral"][i]

    def value(self, field, i=0):
        f = self.entry(i)[field]
        return f["value"], f["status"]

    def asks(self, field):
        return self.next["kind"] in ("ask", "repeat") and (self.next.get("path") or "").endswith("/" + field)

    def say(self, text, by=None):
        n = self.next
        expecting = ({"kind": "confirm", "attempt": 0, "readback": n["readback_token"]} if n["kind"] == "readback"
                     else {"kind": "answer", "path": n["path"], "attempt": 0 if n["kind"] == "ask" else 1})
        r = self.c.post("/api/visit/turn", json={"lang": self.lang, "visit": self.body["visit"], "transcript": text,
                                                 "expecting": expecting})
        assert r.status_code == 200, r.text
        self.body = r.json()
        if by:
            assert self.body["provider"]["extraction"] == by and self.body["inference"] is None, self.body["provider"]
        return self


ANONYMOUS = {
    "en": "Today I visited one house in Rampur. Someone in the house has a fever.",
    "hi": "आज रामपुर में एक घर गई। घर में किसी को बुखार है।",
    "bn": "আজ সোনারপুরে একটা বাড়ি গেলাম। বাড়িতে কারও জ্বর।",
}


@pytest.mark.parametrize("lang, name", [("en", "Rahul."), ("hi", "राहुल।"), ("bn", "রাহুল।")])
def test_a_a_name_answer_is_the_patient(client, lang, name):
    t = Talk(client, lang, ANONYMOUS[lang])
    assert t.asks("person_name"), t.next
    t.say(name, by="deterministic-identity")
    assert t.value("person_name") == (name.rstrip("।."), "confirmed")
    assert t.value("relation") == ("self", "confirmed")
    assert t.asks("duration_days"), t.next          # not "is Rahul the one who is unwell?", not the name again


@pytest.mark.parametrize("lang, reply, name, relation", [
    ("en", "My mother Sita.", "Sita", "mother"), ("en", "Rahul, my brother.", "Rahul", "brother"),
    ("hi", "मेरी माँ सीता।", "सीता", "mother"), ("bn", "আমার মা সীতা।", "সীতা", "mother"),
])
def test_b_an_explicit_relation_is_kept(client, lang, reply, name, relation):
    t = Talk(client, lang, ANONYMOUS[lang])
    t.say(reply, by="deterministic-identity")
    assert t.value("patient_name") == (name, "confirmed")
    assert t.value("relation") == (relation, "confirmed")
    assert t.asks("duration_days"), t.next


def test_c_d_e_duration_is_asked_once_and_read_from_a_short_answer(client):
    t = Talk(client, "en", "Today I visited one house in Rampur. Rahul has been unwell. He is 30 years old.")
    assert t.value("relation") == ("self", "confirmed")
    # no problem was named: the existing workflow asks it first (symptoms are required), then how long
    assert t.asks("symptoms") and t.next["text"] == "What problem does Rahul have?", t.next
    t.say("He has a fever.")
    assert t.value("symptoms") == ("fever", "confirmed"), t.entry()["symptoms"]
    assert t.asks("duration_days") and t.next["text"] == "How long has Rahul been unwell?", t.next   # any unit (29 Nov)
    t.say("Since yesterday.", by="deterministic-duration")
    assert t.value("duration_days") == (1, "confirmed")
    assert t.entry()["duration_days"]["evidence"] == "Since yesterday."     # her words are kept
    assert t.asks("referred"), t.next
    stated = Talk(client, "en", "Today I visited one house in Rampur. Rahul has been unwell for four days. He is 30 years old.")
    assert stated.value("duration_days") == (4, "confirmed")
    assert stated.asks("symptoms") and not stated.asks("duration_days"), stated.next   # the problem, not how long again
    stated.say("A cough.")
    assert stated.asks("referred"), stated.next                              # how long is never asked


def test_f_g_h_referral_status_then_destination_only_after_yes(client):
    report = "Today I visited one house in Rampur. Rahul has had a fever for three days. He is 30 years old."
    yes = Talk(client, "en", report)
    assert yes.asks("referred") and yes.next["text"] == "Did you refer Rahul to a health facility?", yes.next
    yes.say("Yes.", by="deterministic-referral")
    assert yes.asks("referred_to") and yes.next["text"] == "Where did you refer Rahul?", yes.next
    yes.say("PHC.", by="deterministic-referral")
    assert yes.value("referred_to") == ("PHC", "confirmed") and yes.next["kind"] == "readback", yes.next
    no = Talk(client, "en", report)
    no.say("No, I did not refer him.", by="deterministic-referral")
    assert no.value("referred") == ("no", "confirmed") and no.value("referred_to") == ("No referral", "confirmed")
    assert no.next["kind"] == "readback" and "You did not refer Rahul." in no.next["text"], no.next
    stated = Talk(client, "en", "Today I visited one house in Rampur. Rahul has had a fever for four days. "
                                "I referred Rahul to the PHC. He is 30 years old.")
    assert stated.value("referred") == ("yes", "confirmed") and stated.value("referred_to") == ("PHC", "confirmed")
    assert stated.next["kind"] == "readback", stated.next                   # no referral question at all


@pytest.mark.parametrize("lang, first, correction, new", [
    ("en", "The patient's name is Rahul.", "Sorry, I meant Rohit.", "Rohit"),
    ("hi", "राहुल।", "माफ़ कीजिए, नाम रोहित है।", "रोहित"),
    ("bn", "রাহুল।", "দুঃখিত, নাম রোহিত।", "রোহিত"),
])
def test_i_a_name_correction_renames_the_same_patient(client, lang, first, correction, new):
    t = Talk(client, lang, ANONYMOUS[lang])
    t.say(first, by="deterministic-identity")
    before = {f: t.value(f) for f in ("symptoms", "relation")}
    t.say(correction, by="deterministic-correction")
    assert len(t.body["visit"]["entries"]) == 1
    assert t.value("person_name") == (new, "confirmed")
    assert {f: t.value(f) for f in before} == before
    assert t.asks("duration_days"), t.next                                   # the open question is asked again, renamed


def test_j_two_patients_in_one_household(client):
    t = Talk(client, "en", "Today I visited one house in Rampur. Ramesh ji's son Rahul has had a fever for three days and "
                           "I referred him to the PHC. His daughter Priya has had a cough for two days and was not referred. "
                           "Rahul is 7 years old.")
    sick = [e for e in t.body["visit"]["entries"] if e["type"] == "sick_referral"]
    assert len(sick) == 2, sick
    by_name = {(e["patient_name"]["value"] or e["person_name"]["value"]): e for e in sick}
    assert set(by_name) == {"Rahul", "Priya"}, by_name
    assert by_name["Rahul"]["referred_to"]["value"] == "PHC" and by_name["Priya"]["referred_to"]["value"] == "No referral"
    assert t.asks("age_years") and t.next["text"] == "How old is Priya?", t.next
    t.say("Five years.", by="deterministic-age")
    assert t.next["kind"] == "readback" and "your" not in t.next["text"], t.next
    t.say("Not Priya, Pooja.", by="deterministic-correction")
    names = [e["patient_name"]["value"] or e["person_name"]["value"] for e in t.body["visit"]["entries"] if e["type"] == "sick_referral"]
    assert sorted(names) == ["Pooja", "Rahul"]


@pytest.mark.parametrize("lang, report, reply, place", [
    ("hi", "आज रामपुर में एक घर गई। राहुल को तीन दिन से fever है, उम्र 30 साल।", "हाँ, PHC refer किया", "PHC"),
    ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুলের তিন দিন ধরে fever, বয়স 30 বছর।", "হ্যাঁ, CHC তে refer করেছি", "CHC"),
    ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুলের গতকাল থেকে জ্বর, বয়স 30 বছর।", "না, রেফার করিনি।", "No referral"),
])
def test_k_code_mixed_reports_and_answers(client, lang, report, reply, place):
    t = Talk(client, lang, report)
    assert t.value("relation") == ("self", "confirmed"), t.entry()           # the named subject is the patient
    assert t.asks("referred"), t.next
    t.say(reply, by="deterministic-referral")
    assert t.value("referred_to") == (place, "confirmed") and t.next["kind"] == "readback", t.next


@pytest.mark.parametrize("lang, name, days, yes, where, age", [
    ("en", "Rahul.", "Three days.", "Yes.", "PHC.", "Thirty years."),
    ("hi", "राहुल।", "तीन दिन से।", "हाँ", "पी एच सी", "तीस साल।"),
    ("bn", "রাহুল।", "তিন দিন।", "হ্যাঁ", "পি এইচ সি", "ত্রিশ বছর।"),
])
def test_the_whole_visit_is_saved_once_as_read_back(client, lang, name, days, yes, where, age):
    t = Talk(client, lang, ANONYMOUS[lang])
    asked = []
    for reply in (name, days, yes, where, age):
        asked.append(t.next["path"].split("/")[-1])
        t.say(reply)
    assert asked == ["person_name", "duration_days", "referred", "referred_to", "age_years"]
    assert t.next["kind"] == "readback"
    readback = t.next["text"]
    for said in (name.rstrip("।."), "3", "PHC", "30"):
        assert said in readback, readback
    t.say({"en": "Yes.", "hi": "हाँ", "bn": "হ্যাঁ"}[lang])
    assert t.next["kind"] == "ready_to_save"
    visit = t.body["visit"]
    assert t.c.put(f"/api/visits/{visit['id']}", json=visit).json()["created"] is True
    assert t.c.put(f"/api/visits/{visit['id']}", json=visit).json()["created"] is False     # saved exactly once
    stored = [v for v in t.c.get(f"/api/visits?worker_id={WORKER[lang]}").json() if v["visit"]["id"] == visit["id"]]
    assert len(stored) == 1 and stored[0]["is_complete"] is True
    e = stored[0]["visit"]["entries"][0]
    assert ((e["person_name"]["value"], e["relation"]["value"], e["duration_days"]["value"], e["referred"]["value"],
             e["referred_to"]["value"], e["age_years"]["value"]) == (name.rstrip("।."), "self", 3, "yes", "PHC", 30))
