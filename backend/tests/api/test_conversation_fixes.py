"""The four conversation failures (29 Nov): patient name and relationship, illness duration, referral status then
destination, and short answers read in the context of the question asked.

The report is "extracted" by a mocked Gemma that returns a fixed draft, so each test controls the starting record. Every
later turn here must be decided deterministically: the mock answers any turn call with "unclear", so a test fails if a
short answer still depends on the model.
"""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.extract_ollama import OllamaExtractor

NONE = {"value": None, "evidence": "", "confidence": 0.0, "unknown": False}


def F(value, evidence=None, confidence=0.95):
    return {"value": value, "evidence": evidence if evidence is not None else str(value), "confidence": confidence, "unknown": False}


def sick(**fields):
    base = {k: NONE for k in ("person_name", "relation", "patient_name", "age_years", "symptoms", "duration_days",
                              "referred", "referred_to")}
    return {"type": "sick_referral", **base, **fields}


def gemma(entries, village="Rampur", houses=("1", 1), reply=None):
    draft = {"village": F(village), "households_visited": F(houses[1], houses[0]), "entries": entries}
    calls = []

    def handler(r):
        if r.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:latest"}]})
        if r.url.path in ("/api/generate", "/api/ps"):
            return httpx.Response(200, json={"done": True, "models": []})
        body = json.loads(r.content)
        is_turn = "intent" in json.dumps(body.get("format", {}))
        calls.append("turn" if is_turn else "extract")
        content = (reply or {"intent": "unclear", "ops": []}) if is_turn else draft
        return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(content, ensure_ascii=False)},
                                         "done": True, "total_duration": 1_000_000})
    return OllamaExtractor("http://ollama:11434", "gemma4:latest", transport=httpx.MockTransport(handler)), calls


class Visit:
    """One conversation through the real API."""

    def __init__(self, settings, lang, report, entries, worker="demo-asha-1", village=None, houses=None):
        self.c = TestClient(create_app(settings))
        self.lang = lang
        village = village or {"en": "Rampur", "hi": "रामपुर", "bn": "সোনারপুর"}[lang]
        houses = houses or {"en": ("one", 1), "hi": ("एक", 1), "bn": ("একটা", 1)}[lang]
        self.c.app.state.providers.extraction_live, self.model_calls = gemma(entries, village=village, houses=houses)
        r = self.c.post("/api/visit/start", json={"lang": lang, "worker_id": worker, "transcript": report, "source": "typed"})
        assert r.status_code == 200, r.text
        self.body = r.json()

    @property
    def next(self):
        return self.body["next"]

    @property
    def entries(self):
        return self.body["visit"]["entries"]

    def field(self, name, i=0):
        f = self.entries[i][name]
        return f["value"], f["status"]

    def say(self, text):
        n = self.next
        if n["kind"] == "readback":
            expecting = {"kind": "confirm", "attempt": 0, "readback": n["readback_token"]}
        else:
            expecting = {"kind": "answer", "path": n["path"], "attempt": 0 if n["kind"] == "ask" else 1}
        r = self.c.post("/api/visit/turn", json={"lang": self.lang, "visit": self.body["visit"], "transcript": text,
                                                 "source": "typed", "expecting": expecting})
        assert r.status_code == 200, r.text
        self.body = r.json()
        return self

    def asked(self, field):
        return self.next["kind"] in ("ask", "repeat") and (self.next.get("path") or "").endswith("/" + field)

    def save(self):
        """Confirm with a plain yes and save; returns the stored record as the server reads it back."""
        assert self.next["kind"] == "readback", self.next
        self.say({"en": "Yes.", "hi": "हाँ", "bn": "হ্যাঁ"}[self.lang])
        assert self.next["kind"] == "ready_to_save", self.next
        v = self.body["visit"]
        assert self.c.put(f"/api/visits/{v['id']}", json=v).json()["created"] is True
        assert self.c.put(f"/api/visits/{v['id']}", json=v).json()["created"] is False          # saved exactly once
        stored = [x for x in self.c.get(f"/api/visits?worker_id={v['worker_id']}").json() if x["visit"]["id"] == v["id"]]
        assert len(stored) == 1
        return stored[0]["visit"]


REPORT = {"en": "Today I visited one house in Rampur. Someone in the house has a fever for three days. I referred them to the PHC.",
          "hi": "आज रामपुर में एक घर गई। घर में किसी को तीन दिन से बुखार है, पी एच सी भेजा।",
          "bn": "আজ সোনারপুরে একটা বাড়ি গেলাম। বাড়িতে কারও তিন দিন ধরে জ্বর, পি এইচ সি-তে পাঠিয়েছি।"}
FEVER = {"en": ("fever", "fever"), "hi": ("बुखार", "बुखार"), "bn": ("জ্বর", "জ্বর")}
DAYS = {"en": "three days", "hi": "तीन दिन से", "bn": "তিন দিন ধরে"}
PHC = {"en": "PHC", "hi": "पी एच सी", "bn": "পি এইচ সি"}


def anonymous_patient(lang):
    """Someone in the house is ill: symptom, duration and referral are stated, the patient's name and age are not."""
    return [sick(symptoms=F(*FEVER[lang]), duration_days=F(3, DAYS[lang]), referred_to=F("PHC", PHC[lang]))]


# --- A. a name given as the answer to the patient-name question is the patient (relation self) ---

@pytest.mark.parametrize("lang, reply, name", [
    ("en", "Rahul.", "Rahul"), ("en", "The patient's name is Rahul.", "Rahul"), ("en", "rahul", "rahul"),
    ("hi", "राहुल।", "राहुल"), ("hi", "उसका नाम राहुल है।", "राहुल"),
    ("bn", "রাহুল।", "রাহুল"), ("bn", "ওর নাম রাহুল।", "রাহুল"),
])
def test_a_name_answer_is_the_patient_with_relation_self(settings, lang, reply, name):
    v = Visit(settings, lang, REPORT[lang], anonymous_patient(lang))
    assert v.asked("person_name"), v.next
    v.say(reply)
    assert v.field("person_name") == (name, "confirmed")
    assert v.field("relation") == ("self", "confirmed")
    assert not v.asked("relation") and not v.asked("person_name")          # no identity question, no second name question
    assert v.model_calls == ["extract"]                                     # decided without the model


# --- B. an explicit relationship in the answer is kept, never overwritten with self ---

@pytest.mark.parametrize("lang, reply, name, relation", [
    ("en", "My mother Sita.", "Sita", "mother"), ("en", "My son Rahul.", "Rahul", "son"),
    ("en", "My wife Priya.", "Priya", "wife"), ("en", "My father Amit.", "Amit", "father"),
    ("en", "Rahul, my brother.", "Rahul", "brother"),
    ("hi", "मेरी माँ सीता।", "सीता", "mother"), ("hi", "मेरा बेटा राहुल।", "राहुल", "son"),
    ("bn", "আমার মা সীতা।", "সীতা", "mother"), ("bn", "আমার ভাই রাহুল।", "রাহুল", "brother"),
])
def test_an_explicit_relationship_is_kept(settings, lang, reply, name, relation):
    v = Visit(settings, lang, REPORT[lang], anonymous_patient(lang))
    v.say(reply)
    assert v.field("patient_name") == (name, "confirmed")
    assert v.field("relation") == (relation, "confirmed")
    assert not v.asked("relation") and not v.asked("person_name")
    assert v.model_calls == ["extract"]


def test_a_named_patient_in_the_report_is_not_asked_about(settings):
    # "Rahul is unwell" names the patient as the subject of the illness: no "Rahul, or someone in their family?"
    v = Visit(settings, "en", "Today I visited one house in Rampur. Rahul is unwell with a cough for two days. "
                              "I referred him to the PHC. He is 30 years old.",
              [sick(person_name=F("Rahul"), relation=F("self", "Rahul is unwell"), symptoms=F("cough"),
                    duration_days=F(2, "two days"), referred_to=F("PHC"), age_years=F(30, "30 years old"))])
    assert v.field("relation") == ("self", "confirmed")
    assert v.next["kind"] == "readback", v.next


@pytest.mark.parametrize("lang, report, name", [
    ("en", "Today I visited one house in Rampur. Rahul is unwell with a cough. He is 30 years old.", "Rahul"),
    ("hi", "आज रामपुर में एक घर गई। राहुल को कल से बुखार है, उम्र 30 साल।", "राहुल"),
])
def test_a_name_gemma_puts_in_patient_name_with_no_one_else_named_is_the_named_patient(settings, lang, report, name):
    # real Gemma 4 gives the subject's name as patient_name and leaves person_name empty: it must not ask the name again
    v = Visit(settings, lang, report, [sick(patient_name=F(name), symptoms=F(FEVER[lang][0] if lang == "hi" else "cough"),
                                            age_years=F(30, "30"))])
    assert v.field("person_name") == (name, "confirmed")
    assert v.field("relation") == ("self", "confirmed")
    assert v.field("patient_name") == (None, "missing")
    assert not v.asked("person_name") and not v.asked("relation")


@pytest.mark.parametrize("lang, report, first, second", [
    ("en", "Today I visited one house in Rampur. Ramesh ji's son Rahul has had a fever for three days and I referred him to "
           "the PHC. His daughter Priya has had a cough for two days and was not referred. Rahul is 7 years old. Priya is 5.",
     ("Rahul", "son", "fever", "three days"), ("Priya", "daughter", "cough", "two days")),
    ("hi", "आज रामपुर में एक घर गई। रमेश जी के बेटे राहुल को तीन दिन से बुखार है, पी एच सी भेजा। उनकी बेटी प्रिया को दो दिन "
           "से खांसी है, रेफ़र नहीं किया। राहुल 7 साल का है। प्रिया 5 साल की है।",
     ("राहुल", "son", "बुखार", "तीन दिन से"), ("प्रिया", "daughter", "खांसी", "दो दिन")),
])
def test_a_name_right_after_its_relation_word_is_that_relative_not_the_named_person(settings, lang, report, first, second):
    # real Gemma 4 gives "Rahul" + son and "Priya" + daughter as person_name: read as named, that is "Rahul's son"
    said_as = {"son": {"en": "son", "hi": "बेटे"}, "daughter": {"en": "daughter", "hi": "बेटी"}}   # the words Gemma quotes
    entries = [sick(person_name=F(name), relation=F(rel, said_as[rel][lang]), symptoms=F(symptom), duration_days=F(n, days),
                    age_years=F(age, str(age)),
                    **({"referred_to": F("PHC", {"en": "PHC", "hi": "पी एच सी"}[lang])} if i == 0 else
                       {"referred": F("no", {"en": "not referred", "hi": "रेफ़र नहीं किया"}[lang])}))
               for i, ((name, rel, symptom, days), n, age) in enumerate(((first, 3, 7), (second, 2, 5)))]
    v = Visit(settings, lang, report, entries)
    for i, (name, rel, _, _) in enumerate((first, second)):
        assert v.field("patient_name", i) == (name, "confirmed")
        assert v.field("person_name", i) == (None, "missing")
        assert v.field("relation", i) == (rel, "confirmed")
    assert v.next["kind"] == "readback", v.next
    if lang == "en":
        assert "Rahul (son)" in v.next["text"] and "Priya (daughter)" in v.next["text"] and "Rahul's" not in v.next["text"]


def test_a_name_before_another_relation_word_is_still_the_named_person(settings):
    # "mother Sita" is how she addressed Sita; the patient is Sita's son, as Gemma said
    v = Visit(settings, "en", "Today I visited one house in Rampur. I visited mother Sita. Her son has a fever for two days.",
              [sick(person_name=F("Sita"), relation=F("son", "Her son"), symptoms=F("fever"), duration_days=F(2, "two days"))])
    assert v.field("person_name") == ("Sita", "confirmed") and v.field("patient_name") == (None, "missing")
    assert v.next["text"] == "Did you refer Sita's son to a health facility?"


def test_a_relative_of_someone_unnamed_is_not_read_back_as_her_own(settings):
    # Gemma: "His daughter Priya" with no person_name. "His" is not "my": never "your daughter"
    report = ("Today I visited one house in Rampur. Ramesh ji's son Rahul has had a fever for three days and I referred "
              "him to the PHC. His daughter Priya has had a cough for two days and was not referred. Rahul is 7 years old. "
              "Priya is 5 years old.")
    v = Visit(settings, "en", report, [
        sick(person_name=F("Ramesh ji"), relation=F("son", "Ramesh ji's son"), patient_name=F("Rahul"), symptoms=F("fever"),
             duration_days=F(3, "three days"), referred_to=F("PHC"), age_years=F(7, "7 years old")),
        sick(relation=F("daughter", "His daughter"), patient_name=F("Priya"), symptoms=F("cough"),
             duration_days=F(2, "two days"), referred=F("no", "not referred"), age_years=F(5, "5 years old")),
    ])
    assert v.next["kind"] == "readback", v.next
    text = v.next["text"]
    assert "your" not in text
    assert "Ramesh ji's son Rahul" in text and "Priya (daughter)" in text


@pytest.mark.parametrize("lang, report, name, symptom", [
    ("hi", "आज रामपुर में एक घर गई। राहुल को तीन दिन से बुखार है।", "राहुल", "बुखार"),
    ("hi", "आज रामपुर में एक घर गई। राहुल को तीन दिन से fever है।", "राहुल", "fever"),
    ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুলের তিন দিন ধরে জ্বর।", "রাহুল", "জ্বর"),
    # as speech recognition gives it: no punctuation, so the whole report is one clause
    ("hi", "आज रामपुर में एक घर गई राहुल को तीन दिन से बुखार है", "राहुल", "बुखार"),
    ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম রাহুলের তিন দিন ধরে জ্বর", "রাহুল", "জ্বর"),
])
def test_a_named_subject_of_the_illness_is_the_patient_in_hindi_and_bengali(settings, lang, report, name, symptom):
    v = Visit(settings, lang, report, [sick(person_name=F(name), relation=F("self", name), symptoms=F(symptom),
                                            duration_days=F(3, DAYS[lang]))])
    assert v.field("relation") == ("self", "confirmed")
    assert not v.asked("relation")


@pytest.mark.parametrize("report, relation", [
    # "মেজের" is a misheard "মেয়ের" (daughter's): the word between the name and the fever may be a relative
    ("আজ সোনারপুরে একটা বাড়ি গেলাম। রহিম ভাইয়ের মেজের তিন দিন ধরে জ্বর।", None),
    ("আজ সোনারপুরে একটা বাড়ি গেলাম রহিম ভাইয়ের মেজের তিন দিন ধরে জ্বর", None),
    ("আজ সোনারপুরে একটা বাড়ি গেলাম। রহিম ভাইয়ের বাড়িতে কারও তিন দিন ধরে জ্বর।", ("self", "রহিম ভাই")),
])
def test_an_unknown_word_between_the_name_and_the_illness_is_asked_about(settings, report, relation):
    v = Visit(settings, "bn", report, [sick(person_name=F("রহিম ভাই", "রহিম ভাইয়ের"), symptoms=F("জ্বর"),
                                            duration_days=F(3, DAYS["bn"]),
                                            **({"relation": F(*relation)} if relation else {}))])
    assert v.field("relation")[1] != "confirmed"
    assert v.asked("relation")


def test_someone_in_a_named_household_is_still_asked_about(settings):
    # "fever in Ramesh ji's house" does not say Ramesh ji is ill: that question is still needed
    v = Visit(settings, "hi", "आज रामपुर में एक घर गई। रमेश जी के घर में तीन दिन से बुखार है।",
              [sick(person_name=F("रमेश जी"), relation=F("self", "रमेश जी"), symptoms=F("बुखार"), duration_days=F(3, DAYS["hi"]))])
    assert v.field("relation")[1] != "confirmed"
    assert v.asked("relation")
    assert v.next["text"] == "क्या बीमार रमेश जी खुद हैं, या उनके परिवार का कोई और? कोई और हो, तो रमेश जी से उनका क्या रिश्ता है?"


# --- C / D / E. illness duration ---

def test_c_duration_is_asked_when_illness_has_none(settings):
    v = Visit(settings, "en", "Today I visited one house in Rampur. Rahul is unwell with a cough.",
              [sick(person_name=F("Rahul"), relation=F("self", "Rahul is unwell"), symptoms=F("cough"))])
    assert v.asked("duration_days"), v.next
    assert v.next["text"] == "How long has Rahul been unwell?"   # 29 Nov: any unit, not "for how many days"


@pytest.mark.parametrize("lang, report, symptom, text", [
    ("hi", "आज रामपुर में एक घर गई। राहुल को बुखार है।", "बुखार", "राहुल को बीमार हुए कितना समय हो गया?"),
    ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুলের জ্বর।", "জ্বর", "রাহুল-এর কত সময় ধরে অসুখ?"),
])
def test_c_duration_question_in_hindi_and_bengali(settings, lang, report, symptom, text):
    v = Visit(settings, lang, report, [sick(person_name=F("राहुल" if lang == "hi" else "রাহুল"),
                                            relation=F("self", "राहुल" if lang == "hi" else "রাহুল"), symptoms=F(symptom))])
    assert v.asked("duration_days") and v.next["text"] == text, v.next


def test_d_a_stated_duration_is_not_asked_again(settings):
    v = Visit(settings, "en", "Today I visited one house in Rampur. Rahul has been unwell with a fever for four days.",
              [sick(person_name=F("Rahul"), relation=F("self", "Rahul has been unwell"), symptoms=F("fever"),
                    duration_days=F(4, "four days"))])
    assert v.field("duration_days") == (4, "confirmed")
    assert not v.asked("duration_days") and v.asked("referred"), v.next


@pytest.mark.parametrize("lang, reply, days", [
    ("en", "Three days.", 3), ("en", "For three days.", 3), ("en", "Since yesterday.", 1), ("en", "A week.", 7),
    ("en", "Two weeks.", 14), ("hi", "तीन दिन से।", 3), ("hi", "कल से।", 1), ("hi", "एक हफ्ते से।", 7),
    ("bn", "তিন দিন।", 3), ("bn", "গতকাল থেকে।", 1),
])
def test_e_a_short_duration_answer_is_captured(settings, lang, reply, days):
    name = {"en": "Rahul", "hi": "राहुल", "bn": "রাহুল"}[lang]
    report = {"en": "Today I visited one house in Rampur. Rahul is unwell with a fever.", "hi": "आज रामपुर में एक घर गई। राहुल को बुखार है।",
              "bn": "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুলের জ্বর।"}[lang]
    v = Visit(settings, lang, report, [sick(person_name=F(name), relation=F("self", name), symptoms=F(FEVER[lang][0]))])
    assert v.asked("duration_days")
    v.say(reply)
    assert v.field("duration_days") == (days, "confirmed")
    assert not v.asked("duration_days")
    assert v.body["visit"]["transcript"][-1] == reply                       # her own words are kept as said


# Since 29 Nov "Seven months." and "For 2 hours." are answers in their own unit, read without the model (tests/engine/
# test_duration.py). The model's clipped quote is tested with replies the rules do not read: the model's day count never
# stands. A quote clipped to its number is completed from her words ("seven" → "seven months"), or the value is asked.
@pytest.mark.parametrize("reply, quote, stored", [("He has been coughing for seven months now.", "seven", "7 months"),
                                                  ("Two or three days.", "three days", None),
                                                  ("He has been coughing for 2 hours now.", "2", "2 hours")])
def test_e_a_clipped_model_quote_cannot_turn_another_unit_or_two_numbers_into_days(settings, reply, quote, stored):
    v = Visit(settings, "en", "Today I visited one house in Rampur. Rahul is unwell with a fever.",
              [sick(person_name=F("Rahul"), relation=F("self", "Rahul is unwell"), symptoms=F("fever"))])
    path = v.next["path"]
    days = 3 if "three" in quote else int(quote) if quote.isdigit() else 7
    v.c.app.state.providers.extraction_live, _ = gemma([], reply={"intent": "answer", "ops": [
        {"op": "set", "path": path, "value": days, "evidence": quote}]})
    v.say(reply)
    if stored is None:
        assert v.field("duration_days")[1] != "confirmed"
        assert v.asked("duration_days")
    else:
        assert v.field("duration_days") == (stored, "confirmed")              # her unit, never the model's days
        assert not v.asked("duration_days")


@pytest.mark.parametrize("reply", ["A few days.", "Two or three days."])
def test_e_an_unclear_duration_is_asked_again_never_guessed(settings, reply):
    v = Visit(settings, "en", "Today I visited one house in Rampur. Rahul is unwell with a fever.",
              [sick(person_name=F("Rahul"), relation=F("self", "Rahul is unwell"), symptoms=F("fever"))])
    v.say(reply)
    assert v.field("duration_days")[1] != "confirmed"
    assert v.asked("duration_days")


# --- F / G / H. referral: status first, destination only after yes ---

def referral_visit(settings, lang="en"):
    name = {"en": "Rahul", "hi": "राहुल", "bn": "রাহুল"}[lang]
    report = {"en": "Today I visited one house in Rampur. Rahul is unwell with a fever for three days. He is 30 years old.",
              "hi": "आज रामपुर में एक घर गई। राहुल को तीन दिन से बुखार है, उम्र 30 साल।",
              "bn": "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুলের তিন দিন ধরে জ্বর, বয়স 30 বছর।"}[lang]
    return Visit(settings, lang, report, [sick(person_name=F(name), relation=F("self", name), symptoms=F(FEVER[lang][0]),
                                               duration_days=F(3, DAYS[lang]), age_years=F(30, "30"))])


@pytest.mark.parametrize("lang, question", [
    ("en", "Did you refer Rahul to a health facility?"),
    ("hi", "क्या आपने राहुल को किसी स्वास्थ्य केंद्र या अस्पताल में रेफ़र किया?"),
    ("bn", "রাহুল-এর ক্ষেত্রে, আপনি কি কোনো স্বাস্থ্যকেন্দ্র বা হাসপাতালে রেফার করেছেন?"),
])
def test_referral_status_is_asked_first(settings, lang, question):
    v = referral_visit(settings, lang)
    assert v.asked("referred") and v.next["text"] == question, v.next


@pytest.mark.parametrize("lang, yes, where, place, destination_q", [
    ("en", "Yes.", "PHC.", "PHC", "Where did you refer Rahul?"),
    # a facility from the pack's list is stored as the list spells it (like "पी एच सी" → PHC)
    ("en", "Yes.", "The district hospital.", "District hospital", "Where did you refer Rahul?"),
    ("hi", "हाँ", "पी एच सी", "PHC", "राहुल को कहाँ रेफ़र किया?"),
    ("bn", "হ্যাঁ", "সি এইচ সি", "CHC", "রাহুল-এর ক্ষেত্রে, কোথায় রেফার করেছেন?"),
])
def test_f_yes_then_the_destination(settings, lang, yes, where, place, destination_q):
    v = referral_visit(settings, lang)
    v.say(yes)
    assert v.field("referred") == ("yes", "confirmed")
    assert v.asked("referred_to") and v.next["text"] == destination_q, v.next
    v.say(where)
    assert v.field("referred_to") == (place, "confirmed")
    assert v.next["kind"] == "readback" and place in v.next["text"], v.next
    assert v.model_calls == ["extract"]


@pytest.mark.parametrize("lang, no", [("en", "No, I did not refer him."), ("en", "No."), ("hi", "नहीं, रेफ़र नहीं किया।"),
                                      ("bn", "না, রেফার করিনি।")])
def test_g_no_skips_the_destination(settings, lang, no):
    v = referral_visit(settings, lang)
    v.say(no)
    assert v.field("referred") == ("no", "confirmed")
    assert v.field("referred_to") == ("No referral", "confirmed")
    assert v.next["kind"] == "readback", v.next                               # no "where?" after a no
    assert v.model_calls == ["extract"]


def test_g_a_facility_named_in_reply_to_the_status_question_answers_both(settings):
    v = referral_visit(settings)
    v.say("Yes, to the CHC.")
    assert v.field("referred") == ("yes", "confirmed") and v.field("referred_to") == ("CHC", "confirmed")
    assert v.next["kind"] == "readback"


@pytest.mark.parametrize("ops, referred, place", [
    # Gemma changes only the destination: the newer answer wins over the older yes
    ([{"op": "set", "path": "referred_to", "value": "No referral", "evidence": "I did not refer him"}], "no", "No referral"),
    # Gemma changes only whether she referred: the old destination goes with the old yes
    ([{"op": "set", "path": "referred", "value": "no", "evidence": "I did not refer him"}], "no", "No referral"),
])
def test_a_referral_corrected_at_the_read_back_settles_both_fields(settings, ops, referred, place):
    v = referral_visit(settings)
    v.say("Yes.").say("PHC.")
    assert v.next["kind"] == "readback"
    base = f"entries/{v.entries[0]['id']}/"
    v.c.app.state.providers.extraction_live, _ = gemma([], reply={"intent": "correct", "ops": [
        {**op, "path": base + op["path"]} for op in ops]})
    v.say("No, I did not refer him.")
    assert v.field("referred") == (referred, "confirmed")
    assert v.field("referred_to") == (place, "confirmed")
    assert v.next["kind"] == "readback" and "You did not refer Rahul." in v.next["text"], v.next


def test_a_correction_is_kept_when_the_model_also_restates_unchanged_fields(settings):
    # real Gemma 4 (1 run in 4): the houses correction plus every other field restated, quoting words not in the reply
    v = Visit(settings, "en", "Today I visited one house in Rampur. Rahul has had a fever for three days. "
                              "I referred Rahul to the PHC. He is 30 years old.",
              [sick(person_name=F("Rahul"), relation=F("self", "Rahul has had a fever"), symptoms=F("fever"),
                    duration_days=F(3, "three days"), referred_to=F("PHC"), age_years=F(30, "30 years old"))])
    assert v.next["kind"] == "readback"
    base = f"entries/{v.entries[0]['id']}/"
    before = {f: v.entries[0][f] for f in ("symptoms", "age_years", "referred_to")}
    v.c.app.state.providers.extraction_live, _ = gemma([], reply={"intent": "correct", "ops": [
        {"op": "set", "path": base + "symptoms", "value": "fever", "evidence": "fever"},
        {"op": "set", "path": base + "age_years", "value": 30, "evidence": "30"},
        {"op": "set", "path": base + "referred_to", "value": "PHC", "evidence": "PHC"},
        {"op": "set", "path": "households_visited", "value": 2, "evidence": "two houses"}]})
    v.say("No, I visited two houses.")
    assert v.body["intent"] == "correct"
    assert v.body["visit"]["households_visited"]["value"] == 2
    assert {f: v.entries[0][f] for f in before} == before          # restated fields untouched, not re-sourced


@pytest.mark.parametrize("lang, correction, houses", [
    ("hi", "नहीं, घर नौ थे", 9), ("hi", "आठ नहीं, नौ घर थे", 9), ("en", "No, I visited nine houses.", 9),
    ("bn", "না, বাড়ি নয়টা ছিল", 9),
])
def test_a_one_number_read_back_correction_is_applied_and_read_back_afresh(settings, lang, correction, houses):
    report = {"en": "Today I visited eight houses in Rampur. Rahul has had a fever for three days. I referred Rahul to the "
                    "PHC. He is 30 years old.",
              "hi": "आज रामपुर में आठ घर गई। राहुल को तीन दिन से बुखार है, पी एच सी भेजा। उम्र 30 साल।",
              "bn": "আজ সোনারপুরে আটটা বাড়ি গেলাম। রাহুলের তিন দিন ধরে জ্বর, পি এইচ সি-তে পাঠিয়েছি। বয়স 30 বছর।"}[lang]
    name = {"en": "Rahul", "hi": "राहुल", "bn": "রাহুল"}[lang]
    v = Visit(settings, lang, report, [sick(person_name=F(name), relation=F("self", name), symptoms=F(FEVER[lang][0]),
                                            duration_days=F(3, DAYS[lang]), referred_to=F("PHC", PHC[lang]),
                                            age_years=F(30, "30"))],
              houses={"en": ("eight houses", 8), "hi": ("आठ घर", 8), "bn": ("আটটা বাড়ি", 8)}[lang])
    assert v.next["kind"] == "readback", v.next
    old_token = v.next["readback_token"]
    before = {f: v.entries[0][f] for f in ("person_name", "relation", "symptoms", "duration_days", "referred_to", "age_years")}
    v.say(correction)
    assert v.body["provider"]["extraction"] == "deterministic-correction" and v.body["inference"] is None
    assert v.model_calls == ["extract"]                                         # Gemma was not asked
    assert v.body["intent"] == "correct" and v.body["visit"]["households_visited"]["value"] == houses
    assert v.body["visit"]["households_visited"]["status"] == "confirmed"
    assert {f: v.entries[0][f] for f in before} == before                      # nothing else changes
    assert v.next["kind"] == "readback" and v.next["readback_token"] != old_token and str(houses) in v.next["text"]
    # the yes to the old read-back no longer confirms anything
    stale = v.c.post("/api/visit/turn", json={"lang": lang, "visit": v.body["visit"], "transcript": {"en": "Yes.", "hi": "हाँ",
                     "bn": "হ্যাঁ"}[lang], "expecting": {"kind": "confirm", "attempt": 0, "readback": old_token}}).json()
    assert stale["next"]["kind"] == "readback" and stale["visit"]["confirmed_at"] is None
    assert v.c.put(f"/api/visits/{stale['visit']['id']}", json=stale["visit"]).status_code == 422   # unconfirmed: no save
    stored = v.save()                                                           # a yes to the fresh read-back saves it
    assert stored["households_visited"]["value"] == houses


@pytest.mark.parametrize("lang, reply, quote", [
    ("hi", "घर नौ नहीं थे", "घर नौ"),          # "there were not nine houses": nine is rejected, nothing given instead
    ("hi", "आठ या नौ घर", "नौ घर"),            # "eight or nine houses": two numbers, a clipped quote of one
    ("en", "Eight or nine houses.", "nine houses"),
    ("hi", "आठ नौ घर थे", "नौ घर"),            # "दस-बारह"-style: two numbers side by side
])
def test_a_negated_or_ambiguous_count_from_the_model_is_not_confirmed(settings, lang, reply, quote):
    # real Gemma 4 set the houses to 9 for each of these, quoting only the "nine"
    v = referral_visit(settings, lang)
    v.say({"en": "Yes.", "hi": "हाँ"}[lang]).say({"en": "PHC.", "hi": "पी एच सी"}[lang])
    assert v.next["kind"] == "readback"
    v.c.app.state.providers.extraction_live, _ = gemma([], reply={"intent": "correct", "ops": [
        {"op": "set", "path": "households_visited", "value": 9, "evidence": quote}]})
    v.say(reply)
    assert v.body["provider"]["extraction"].startswith("ollama:")
    assert v.body["visit"]["households_visited"]["status"] != "confirmed"
    assert v.next["kind"] == "ask" and v.next["path"] == "households_visited", v.next   # asked again, never read back as fact


@pytest.mark.parametrize("reply", ["नहीं घर नौ थे", "नहीं, घर नौ थे"])   # as speech recognition gives it, and typed
def test_a_reply_that_starts_with_no_still_corrects_the_count(settings, reply):
    v = referral_visit(settings, "hi")
    v.say("हाँ").say("पी एच सी")
    v.say(reply)
    assert v.body["visit"]["households_visited"]["value"] == 9 and v.body["visit"]["households_visited"]["status"] == "confirmed"
    assert v.next["kind"] == "readback"


def test_a_number_her_words_give_for_one_field_is_never_written_to_another(settings):
    # real Gemma 4 (2 runs in 5): "नहीं, घर नौ थे" (no, there were nine houses) written to the patient's "count"
    v = referral_visit(settings, "hi")
    v.say("हाँ").say("पी एच सी")
    assert v.next["kind"] == "readback"
    # a reply the app leaves to Gemma (the 8 she rejects is not the 1 read back), so Gemma's field choice is checked
    v.c.app.state.providers.extraction_live, _ = gemma([], reply={"intent": "correct", "ops": [
        {"op": "set", "path": f"entries/{v.entries[0]['id']}/count", "value": 9, "evidence": "नौ घर"}]})
    v.say("नौ घर, आठ नहीं")
    assert v.body["provider"]["extraction"].startswith("ollama:")
    assert v.body["intent"] == "unclear"
    assert v.entries[0]["count"]["value"] is None and v.body["visit"]["households_visited"]["value"] == 1


def test_a_model_change_not_in_her_words_still_rejects_the_reply(settings):
    v = referral_visit(settings)
    v.say("Yes.").say("PHC.")
    base = f"entries/{v.entries[0]['id']}/"
    v.c.app.state.providers.extraction_live, _ = gemma([], reply={"intent": "correct", "ops": [
        {"op": "set", "path": base + "age_years", "value": 31, "evidence": "31"},           # not said: a real change
        {"op": "set", "path": "households_visited", "value": 2, "evidence": "two houses"}]})
    v.say("No, I visited two houses and the village is Rampur.")      # two fields: left to Gemma
    assert v.body["provider"]["extraction"].startswith("ollama:")
    assert v.body["intent"] == "unclear" and v.body["visit"]["households_visited"]["value"] == 1


def test_h_a_referral_stated_in_the_report_needs_no_referral_questions(settings):
    v = Visit(settings, "en", "Today I visited one house in Rampur. Rahul has had a fever for four days. "
                              "I referred Rahul to the district hospital. He is 30 years old.",
              [sick(person_name=F("Rahul"), relation=F("self", "Rahul has had a fever"), symptoms=F("fever"),
                    duration_days=F(4, "four days"), referred_to=F("district hospital"), age_years=F(30, "30 years old"))])
    assert v.field("referred") == ("yes", "confirmed")
    assert v.field("referred_to") == ("district hospital", "confirmed")
    assert v.next["kind"] == "readback", v.next


# --- I. a name correction updates the same patient and keeps everything else ---

@pytest.mark.parametrize("lang, first, correction, old, new", [
    ("en", "Rahul.", "Sorry, I meant Rohit.", "Rahul", "Rohit"),
    ("hi", "राहुल।", "माफ़ कीजिए, नाम रोहित है।", "राहुल", "रोहित"),
    ("bn", "রাহুল।", "দুঃখিত, নাম রোহিত।", "রাহুল", "রোহিত"),
])
def test_i_a_name_correction_updates_the_same_patient(settings, lang, first, correction, old, new):
    v = Visit(settings, lang, REPORT[lang], anonymous_patient(lang))
    v.say(first)
    before = {k: v.field(k) for k in ("symptoms", "duration_days", "referred_to")}
    v.say(correction)
    assert len(v.entries) == 1
    assert v.field("person_name") == (new, "confirmed") and v.field("relation") == ("self", "confirmed")
    assert {k: v.field(k) for k in before} == before
    assert old not in json.dumps(v.body["next"], ensure_ascii=False)


# --- J. two patients in one household stay separate ---

def test_j_two_patients_keep_their_own_details(settings):
    report = ("Today I visited one house in Rampur. Ramesh ji's son Rahul has had a fever for three days; I referred him "
              "to the PHC. His daughter Priya has a cough for two days, not referred. Rahul is 7 years old.")
    v = Visit(settings, "en", report, [
        sick(person_name=F("Ramesh ji"), relation=F("son", "Ramesh ji's son"), patient_name=F("Rahul"), symptoms=F("fever"),
             duration_days=F(3, "three days"), referred_to=F("PHC"), age_years=F(7, "7 years old")),
        sick(person_name=F("Ramesh ji"), relation=F("daughter", "His daughter"), patient_name=F("Priya"), symptoms=F("cough"),
             duration_days=F(2, "two days"), referred=F("no", "not referred")),
    ])
    assert v.field("patient_name", 0) == ("Rahul", "confirmed") and v.field("patient_name", 1) == ("Priya", "confirmed")
    assert v.field("referred_to", 1) == ("No referral", "confirmed")
    # the only open question is Priya's age, asked by her name, and the answer lands on Priya, not Rahul
    assert v.asked("age_years") and v.next["path"].startswith(f"entries/{v.entries[1]['id']}/")
    assert v.next["text"] == "How old is Priya?"
    v.say("Five years.")
    assert v.field("age_years", 1) == (5, "confirmed") and v.field("age_years", 0) == (7, "confirmed")
    assert v.next["kind"] == "readback"
    text = v.next["text"]
    assert "Rahul" in text and "Priya" in text and "son" in text and "daughter" in text
    v.say("Not Priya, Pooja.")
    assert v.field("patient_name", 1) == ("Pooja", "confirmed") and v.field("patient_name", 0) == ("Rahul", "confirmed")
    stored = v.save()
    assert [e["patient_name"]["value"] for e in stored["entries"]] == ["Rahul", "Pooja"]


# --- the whole flow, saved and read back from the database ---

@pytest.mark.parametrize("lang, name, days, yes, place", [
    ("en", "Rahul.", "Three days.", "Yes.", "PHC."),
    ("hi", "राहुल।", "तीन दिन से।", "हाँ", "पी एच सी"),
    ("bn", "রাহুল।", "তিন দিন।", "হ্যাঁ", "পি এইচ সি"),
])
def test_the_whole_flow_is_saved_as_read_back(settings, lang, name, days, yes, place):
    report = {"en": "Today I visited one house in Rampur. Someone in the house has a fever. The patient is 30 years old.",
              "hi": "आज रामपुर में एक घर गई। घर में किसी को बुखार है, उम्र 30 साल।",
              "bn": "আজ সোনারপুরে একটা বাড়ি গেলাম। বাড়িতে কারও জ্বর, বয়স 30 বছর।"}[lang]
    v = Visit(settings, lang, report, [sick(symptoms=F(FEVER[lang][0]), age_years=F(30, "30"))])
    order = []
    for reply in (name, days, yes, place):
        order.append(v.next["path"].split("/")[-1])
        v.say(reply)
    assert order == ["person_name", "duration_days", "referred", "referred_to"]
    readback = v.next["text"]
    stored = v.save()
    e = stored["entries"][0]
    assert (e["person_name"]["value"], e["relation"]["value"], e["duration_days"]["value"], e["referred"]["value"],
            e["referred_to"]["value"]) == (name.strip("।."), "self", 3, "yes", "PHC")
    assert name.strip("।.") in readback and "3" in readback and "PHC" in readback
