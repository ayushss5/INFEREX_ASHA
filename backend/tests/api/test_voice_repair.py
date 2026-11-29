"""Natural replies at the read-back (defect 1) and illness durations in any unit (defect 2), 29 Nov 2026.

Through the real API. The report is "extracted" by a mocked Gemma that returns a fixed draft; every turn call to it
answers "unclear" and is recorded, so a test fails if a reply still depends on the model, and the model can never
authorise a save. The credential-free Docker path (rules, no Gemma) is tested as well. Fictional names and places.
"""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.api.test_conversation_fixes import DAYS, FEVER, PHC, F, Visit, sick

NAME = {"en": "Rahul", "hi": "राहुल", "bn": "রাহুল"}
REPORT = {"en": "Today I visited eight houses in Rampur. Rahul has had a fever for three days. I referred Rahul to the "
                "PHC. He is 30 years old.",
          "hi": "आज रामपुर में आठ घर गई। राहुल को तीन दिन से बुखार है, पी एच सी भेजा। उम्र 30 साल।",
          "bn": "আজ সোনারপুরে আটটা বাড়ি গেলাম। রাহুলের তিন দিন ধরে জ্বর, পি এইচ সি-তে পাঠিয়েছি। বয়স 30 বছর।"}
HOUSES = {"en": ("eight houses", 8), "hi": ("आठ घर", 8), "bn": ("আটটা বাড়ি", 8)}
FIELDS = ("person_name", "relation", "symptoms", "duration_days", "referred", "referred_to", "age_years")


def at_readback(settings, lang) -> Visit:
    v = Visit(settings, lang, REPORT[lang], [sick(person_name=F(NAME[lang]), relation=F("self", NAME[lang]),
                                                  symptoms=F(FEVER[lang][0]), duration_days=F(3, DAYS[lang]),
                                                  referred_to=F("PHC", PHC[lang]), age_years=F(30, "30"))],
              houses=HOUSES[lang])
    assert v.next["kind"] == "readback", v.next
    return v


def record(v: Visit) -> dict:
    visit = v.body["visit"]
    return {"village": visit["village"], "houses": visit["households_visited"], **{f: visit["entries"][0][f] for f in FIELDS}}


AFFIRM = [
    ("en", "Yes, it is correct."), ("en", "Yes, everything is correct."), ("en", "Everything is correct."),
    ("en", "All the information is correct."), ("en", "Yes, you got it right."), ("en", "Yes, please save it."),
    ("hi", "हाँ, सब सही है।"), ("hi", "बिल्कुल सही है।"), ("hi", "हाँ, सारी जानकारी सही है।"), ("hi", "हाँ, इसे सेव कर दीजिए।"),
    ("hi", "हाँ, everything correct है।"), ("hi", "Yes, सब सही है।"),
    ("bn", "হ্যাঁ, সব ঠিক আছে।"), ("bn", "একদম ঠিক আছে।"), ("bn", "হ্যাঁ, সব তথ্য ঠিক আছে।"), ("bn", "হ্যাঁ, সেভ করে দিন।"),
    ("bn", "হ্যাঁ, সব correct আছে।"), ("bn", "Yes, সব ঠিক আছে।"), ("bn", "হ্যাঁ সব ঠিক আছে"),
]


@pytest.mark.parametrize("lang, text", AFFIRM)
def test_a_natural_confirmation_saves_without_asking_again_or_asking_the_model(settings, lang, text):
    v = at_readback(settings, lang)
    before = record(v)
    v.say(text)
    assert v.body["intent"] == "confirm" and v.next["kind"] == "ready_to_save", v.next
    assert v.body["provider"]["extraction"] == "deterministic-yes-no"
    assert v.model_calls == ["extract"]                                   # Gemma was not asked
    assert record(v) == before                                            # nothing in the record changed
    saved = v.body["visit"]
    assert saved["confirmed_at"] and saved["confirmation_token"]
    assert v.c.put(f"/api/visits/{saved['id']}", json=saved).json()["created"] is True
    assert v.c.put(f"/api/visits/{saved['id']}", json=saved).json()["created"] is False   # saved once


DENY = [
    ("en", "No, it is incorrect."), ("en", "Something is wrong."), ("en", "There is a mistake."), ("en", "Not correct."),
    ("en", "Yes, but the age is wrong."), ("en", "Yes, except the number of houses."),
    ("en", "No, actually everything except the name is correct."),
    ("hi", "नहीं, कुछ गलत है।"), ("hi", "इसमें गलती है।"), ("hi", "सारी जानकारी सही नहीं है।"), ("hi", "हाँ, लेकिन उम्र गलत है।"),
    ("bn", "কিছু ভুল আছে।"), ("bn", "এখানে ভুল আছে।"), ("bn", "না, সব ঠিক নেই।"), ("bn", "হ্যাঁ, কিন্তু নামটা ভুল।"),
]


@pytest.mark.parametrize("lang, text", DENY)
def test_a_rejection_or_a_yes_but_asks_what_to_change_and_writes_nothing(settings, lang, text):
    # real Gemma 4 wrote "গলতি है" into the symptoms and "নামটা ভুল" into the patient's name for some of these
    v = at_readback(settings, lang)
    before = record(v)
    v.say(text)
    assert v.body["intent"] == "deny" and v.next["kind"] == "ask_correction", v.next
    assert v.body["provider"]["extraction"] == "deterministic-yes-no" and v.model_calls == ["extract"]
    assert record(v) == before and v.body["visit"]["confirmed_at"] is None
    assert v.c.put(f"/api/visits/{v.body['visit']['id']}", json=v.body["visit"]).status_code == 422   # nothing to save


UNSURE = [("en", "Maybe everything is correct."), ("en", "I think so."), ("en", "I am not sure."), ("en", "Did I say yes?"),
          ("en", "No, it is correct."), ("hi", "शायद सब सही है।"), ("hi", "सही है ना"), ("bn", "মনে হয় ঠিক আছে।"),
          ("bn", "সব ঠিক আছে না")]


@pytest.mark.parametrize("lang, text", UNSURE)
def test_an_unsure_or_contradictory_reply_is_never_a_confirmation(settings, lang, text):
    v = at_readback(settings, lang)
    before = record(v)
    v.say(text)
    assert v.next["kind"] in ("repeat", "picker", "readback") and v.body["intent"] in ("unclear", "dont_know"), v.next
    assert record(v) == before and v.body["visit"]["confirmed_at"] is None


@pytest.mark.parametrize("lang, correction, yes", [
    ("en", "No, nine houses.", "Yes, everything is correct."),
    ("hi", "नहीं, घर नौ थे।", "हाँ, सब सही है।"),
    ("bn", "না, নয়টা বাড়ি।", "হ্যাঁ, সব ঠিক আছে।"),
])
def test_after_a_correction_the_old_read_back_cannot_be_confirmed_naturally(settings, lang, correction, yes):
    v = at_readback(settings, lang)
    old_token = v.next["readback_token"]
    v.say(correction)
    assert v.body["intent"] == "correct" and v.next["kind"] == "readback" and v.next["readback_token"] != old_token
    stale = v.c.post("/api/visit/turn", json={"lang": lang, "visit": v.body["visit"], "transcript": yes,
                                              "expecting": {"kind": "confirm", "attempt": 0, "readback": old_token}}).json()
    assert stale["next"]["kind"] == "readback" and stale["visit"]["confirmed_at"] is None   # read back afresh, not saved
    v.say(yes)                                                                 # the yes to the fresh read-back saves
    assert v.next["kind"] == "ready_to_save" and v.body["visit"]["households_visited"]["value"] == 9


def test_natural_confirmation_works_without_gemma_as_in_the_credential_free_docker_image(tmp_path):
    settings = Settings(database_url="sqlite://", static_dir=str(tmp_path), demo_seed=False, gemma_enabled=False,
                        extraction_provider="rules")
    c = TestClient(create_app(settings))
    report = "Today I visited 5 houses in Rampur. Ramesh ji's son has had a fever for 3 days. I referred him to the PHC."
    body = c.post("/api/visit/start", json={"lang": "en", "worker_id": "demo-asha-1", "transcript": report}).json()
    answers = {"referred": "Yes, to the PHC.", "referred_to": "PHC.", "age_years": "30 years."}   # what rules mode asks
    while body["next"]["kind"] == "ask":
        field = body["next"]["path"].split("/")[-1]
        body = c.post("/api/visit/turn", json={"lang": "en", "visit": body["visit"], "transcript": answers[field],
                                               "expecting": {"kind": "answer", "path": body["next"]["path"], "attempt": 0}}).json()
    assert body["next"]["kind"] == "readback", body["next"]
    out = c.post("/api/visit/turn", json={"lang": "en", "visit": body["visit"], "transcript": "Yes, everything is correct.",
                                          "expecting": {"kind": "confirm", "attempt": 0,
                                                        "readback": body["next"]["readback_token"]}}).json()
    assert out["intent"] == "confirm" and out["next"]["kind"] == "ready_to_save"
    assert c.put(f"/api/visits/{out['visit']['id']}", json=out["visit"]).json()["created"] is True


# --- defect 2: how long, in any unit -----------------------------------------------------------------------------

NO_DURATION = {"en": "Today I visited eight houses in Rampur. Rahul has a fever. I referred Rahul to the PHC. He is 30 years old.",
               "hi": "आज रामपुर में आठ घर गई। राहुल को बुखार है, पी एच सी भेजा। उम्र 30 साल।",
               "bn": "আজ সোনারপুরে আটটা বাড়ি গেলাম। রাহুলের জ্বর, পি এইচ সি-তে পাঠিয়েছি। বয়স 30 বছর।"}


def at_duration_question(settings, lang) -> Visit:
    v = Visit(settings, lang, NO_DURATION[lang], [sick(person_name=F(NAME[lang]), relation=F("self", NAME[lang]),
                                                       symptoms=F(FEVER[lang][0]), referred_to=F("PHC", PHC[lang]),
                                                       age_years=F(30, "30"))],
              houses=HOUSES[lang])
    assert v.asked("duration_days"), v.next
    return v


DURATIONS = [
    ("en", "Three days.", 3, " for 3 days"), ("en", "Since this morning.", "under 1 day", " since today"),
    ("en", "Twelve hours.", "12 hours", " for 12 hours"), ("en", "Two weeks.", 14, " for 14 days"),
    ("en", "Two months.", "2 months", " for 2 months"), ("en", "One year.", "1 year", " for 1 year"),
    ("en", "One and a half months.", "1.5 months", " for one and a half months"),
    ("en", "Two months and three days.", "2 months 3 days", " for 2 months and 3 days"),
    ("hi", "कल से।", 1, "1 दिन से "), ("hi", "छह महीने से।", "6 months", "6 महीने से "),
    ("hi", "डेढ़ महीने से।", "1.5 months", "डेढ़ महीने से "), ("hi", "ढाई साल से।", "2.5 years", "ढाई साल से "),
    ("hi", "बारह घंटे से।", "12 hours", "12 घंटे से "), ("hi", "आज सुबह से।", "under 1 day", "आज से "),
    ("bn", "দুই সপ্তাহ ধরে।", 14, "14 দিন ধরে "), ("bn", "এক মাস ধরে।", "1 month", "1 মাস ধরে "),
    ("bn", "পাঁচ মাস", "5 months", "5 মাস ধরে "), ("bn", "ফাইভ মান্থস", "5 months", "5 মাস ধরে "),
    ("bn", "দেড় মাস ধরে।", "1.5 months", "দেড় মাস ধরে "), ("bn", "আজ সকাল থেকে।", "under 1 day", "আজ থেকে "),
]


@pytest.mark.parametrize("lang, reply, stored, said", DURATIONS)
def test_a_duration_in_any_unit_is_kept_as_said_and_read_back_naturally(settings, lang, reply, stored, said):
    v = at_duration_question(settings, lang)
    v.say(reply)
    assert v.body["provider"]["extraction"] == "deterministic-duration" and v.model_calls == ["extract"]
    assert v.field("duration_days") == (stored, "confirmed")
    assert v.body["visit"]["entries"][0]["duration_days"]["evidence"] == reply    # her words, as said
    assert v.next["kind"] == "readback" and said in v.next["text"], v.next        # not asked again; said in her unit


@pytest.mark.parametrize("lang, question", [("en", "How long has Rahul been unwell?"),
                                            ("hi", "राहुल को बीमार हुए कितना समय हो गया?"),
                                            ("bn", "রাহুল-এর কত সময় ধরে অসুখ?")])
def test_the_question_asks_how_long_in_any_unit(settings, lang, question):
    assert at_duration_question(settings, lang).next["text"] == question


@pytest.mark.parametrize("lang, reply", [("en", "A few days."), ("en", "Two or three weeks."), ("en", "Five."),
                                         ("en", "A long time."), ("hi", "कुछ दिनों से।"), ("hi", "दो-तीन हफ्ते से।"),
                                         ("bn", "কয়েক দিন ধরে।"), ("bn", "পাঁচ।")])
def test_a_vague_or_unitless_duration_is_asked_again_with_examples_never_guessed(settings, lang, reply):
    v = at_duration_question(settings, lang)
    v.say(reply)
    assert v.field("duration_days")[1] != "confirmed" and v.asked("duration_days")
    hint = {"en": "For example: 3 days, 2 weeks or 2 months.", "hi": "जैसे: 3 दिन, 2 हफ्ते या 2 महीने।",
            "bn": "যেমন: 3 দিন, 2 সপ্তাহ বা 2 মাস।"}[lang]
    assert v.next["text"].endswith(hint), v.next


def test_an_unsure_duration_is_asked_about_and_i_dont_remember_is_kept_as_unknown(settings):
    v = at_duration_question(settings, "en")
    v.say("Maybe two months.")
    assert v.field("duration_days") == ("2 months", "needs_check") and v.asked("duration_days")
    assert v.next["text"].startswith("Please tell me exactly")
    v.say("I don't remember.")
    assert v.field("duration_days") == (None, "missing") and not v.asked("duration_days")   # unknown, not invented


def test_the_last_resort_is_a_text_box_for_the_duration_not_a_keypad_of_days(settings):
    v = at_duration_question(settings, "en")
    path = v.next["path"]
    v.say("A few days.")
    turn = lambda **kw: v.c.post("/api/visit/turn", json={"lang": "en", "visit": v.body["visit"], "source": "picker",
                                                          "expecting": {"kind": "answer", "path": path, "attempt": 1},
                                                          **kw}).json()
    v.body = turn(transcript="Many days.")
    assert v.next["kind"] == "picker" and v.next["picker"] == "text", v.next
    assert "For example" in v.next["text"]
    unclear = turn(picker_value="some days")
    assert unclear["intent"] == "unclear" and unclear["visit"]["entries"][0]["duration_days"]["value"] is None
    typed = turn(picker_value="2 months")
    assert typed["visit"]["entries"][0]["duration_days"]["value"] == "2 months"
    assert typed["visit"]["entries"][0]["duration_days"]["status"] == "confirmed"


@pytest.mark.parametrize("lang, report, quote, model_days, stored", [
    ("en", "Today I visited eight houses in Rampur. Rahul has had a fever for two months. I referred Rahul to the PHC. "
           "He is 30 years old.", "for two months", 60, "2 months"),
    ("bn", "আজ সোনারপুরে আটটা বাড়ি গেলাম। রাহুলের 2 months ধরে জ্বর, পি এইচ সি-তে পাঠিয়েছি। বয়স 30 বছর।",
           "2 months ধরে", 2, "2 months"),     # code-mixed: before 29 Nov this was confirmed as 2 days
    ("hi", "आज रामपुर में आठ घर गई। राहुल को डेढ़ महीने से बुखार है, पी एच सी भेजा। उम्र 30 साल।", "डेढ़ महीने से", 45,
           "1.5 months"),
])
def test_a_models_day_count_for_months_is_replaced_by_her_own_words(settings, lang, report, quote, model_days, stored):
    v = Visit(settings, lang, report, [sick(person_name=F(NAME[lang]), relation=F("self", NAME[lang]),
                                            symptoms=F(FEVER[lang][0]), duration_days=F(model_days, quote),
                                            referred_to=F("PHC", PHC[lang]), age_years=F(30, "30"))],
              houses=HOUSES[lang])
    assert v.field("duration_days") == (stored, "confirmed")
    assert v.next["kind"] == "readback"                                     # stated in the report: not asked again


def test_the_age_in_the_same_report_is_not_mistaken_for_the_duration(settings):
    report = "Today I visited eight houses in Rampur. Rahul is 20 years old and has been unwell for two months."
    v = Visit(settings, "en", report, [sick(person_name=F("Rahul"), relation=F("self", "Rahul is 20"),
                                            symptoms=F("unwell"), age_years=F(20, "20 years old"),
                                            duration_days=F(60, "unwell for two months"))],
              houses=HOUSES["en"])
    assert v.field("age_years") == (20, "confirmed") and v.field("duration_days") == ("2 months", "confirmed")


@pytest.mark.parametrize("lang, correction, stored, said", [
    ("en", "No, it has been two months.", "2 months", " for 2 months"),
    ("hi", "नहीं, दो साल से।", "2 years", "2 साल से "),                     # "साल" is not the age here
    ("bn", "না, দুই মাস ধরে।", "2 months", "2 মাস ধরে "),
    ("en", "No, not three days, two weeks.", 14, " for 14 days"),
])
def test_a_duration_corrected_at_the_read_back_updates_only_the_duration(settings, lang, correction, stored, said):
    v = at_readback(settings, lang)
    old_token, before = v.next["readback_token"], record(v)
    v.say(correction)
    assert v.body["provider"]["extraction"] == "deterministic-correction" and v.model_calls == ["extract"]
    assert v.field("duration_days") == (stored, "confirmed")
    after = record(v)
    assert {k: after[k] for k in after if k != "duration_days"} == {k: before[k] for k in before if k != "duration_days"}
    assert v.next["kind"] == "readback" and v.next["readback_token"] != old_token and said in v.next["text"]
    stale = v.c.post("/api/visit/turn", json={"lang": lang, "visit": v.body["visit"], "transcript": AFFIRM_PLAIN[lang],
                                              "expecting": {"kind": "confirm", "attempt": 0, "readback": old_token}}).json()
    assert stale["next"]["kind"] == "readback" and stale["visit"]["confirmed_at"] is None   # the old yes is void
    stored_visit = v.save()                                                  # a yes to the fresh read-back saves
    assert stored_visit["entries"][0]["duration_days"]["value"] == stored


AFFIRM_PLAIN = {"en": "Yes.", "hi": "हाँ", "bn": "হ্যাঁ"}


def test_an_age_correction_is_still_an_age_and_a_rejected_duration_is_not_applied(settings):
    v = at_readback(settings, "hi")
    v.say("नहीं, उम्र 31 साल है।")
    assert v.field("age_years") == (31, "confirmed") and v.field("duration_days") == (3, "confirmed")
    v = at_readback(settings, "en")
    v.say("Not two months.")   # rejected, nothing given instead: not a duration of two months
    assert v.field("duration_days") == (3, "confirmed")


def test_each_patients_duration_goes_to_that_patient(settings):
    report = "Today I visited two houses in Rampur. Rahul has a fever. Sita has a cough."
    v = Visit(settings, "en", report, [sick(person_name=F("Rahul"), relation=F("self", "Rahul has a fever"), symptoms=F("fever")),
                                       sick(person_name=F("Sita"), relation=F("self", "Sita has a cough"), symptoms=F("cough"))],
              houses=("two houses", 2))
    ids = [e["id"] for e in v.entries]
    durations = {ids[0]: "Two months.", ids[1]: "Three days."}               # Rahul's questions come first, then Sita's
    asked = []
    while v.next["kind"] == "ask":
        entry_id, field = v.next["path"].split("/")[1:]
        asked.append((entry_id, field))
        v.say(durations[entry_id] if field == "duration_days" else {"referred": "No.", "age_years": "30 years."}[field])
    assert [a for a in asked if a[1] == "duration_days"] == [(ids[0], "duration_days"), (ids[1], "duration_days")]
    assert v.field("duration_days", 0) == ("2 months", "confirmed") and v.field("duration_days", 1) == (3, "confirmed")


def test_a_saved_duration_keeps_its_unit_in_the_record_the_table_and_the_export(settings):
    from sqlalchemy import text as sql
    v = at_duration_question(settings, "en")
    v.say("Two months.")
    stored = v.save()
    assert stored["entries"][0]["duration_days"]["value"] == "2 months"
    with v.c.app.state.sessions() as session:
        assert session.execute(sql("select duration_days from visit_entries")).scalars().all() == [None]   # no false days
    rows = v.c.get("/api/visits.csv").text.lstrip("﻿").splitlines()
    header, row = rows[0].split(","), rows[1].split(",")
    assert row[header.index("duration_days")] == "" and row[header.index("duration")] == "2 months"
    assert header[-1] == "duration"                                         # appended: existing columns keep their place


def test_an_exact_day_count_is_saved_as_before(settings):
    from sqlalchemy import text as sql
    v = at_duration_question(settings, "hi")
    v.say("तीन दिन से।")
    v.save()
    with v.c.app.state.sessions() as session:
        assert session.execute(sql("select duration_days from visit_entries")).scalars().all() == [3]
    rows = v.c.get("/api/visits.csv").text.lstrip("﻿").splitlines()
    header, row = rows[0].split(","), rows[1].split(",")
    assert row[header.index("duration_days")] == "3" and row[header.index("duration")] == "3 days"


def test_durations_work_without_gemma_as_in_the_credential_free_docker_image(tmp_path):
    settings = Settings(database_url="sqlite://", static_dir=str(tmp_path), demo_seed=False, gemma_enabled=False,
                        extraction_provider="rules")
    c = TestClient(create_app(settings))
    report = "Today I visited 5 houses in Rampur. Ramesh ji's son has a fever. I referred him to the PHC."
    body = c.post("/api/visit/start", json={"lang": "en", "worker_id": "demo-asha-1", "transcript": report}).json()
    answers = {"duration_days": "Two months.", "referred": "Yes, to the PHC.", "referred_to": "PHC.", "age_years": "30 years."}
    while body["next"]["kind"] == "ask":
        field = body["next"]["path"].split("/")[-1]
        body = c.post("/api/visit/turn", json={"lang": "en", "visit": body["visit"], "transcript": answers[field],
                                               "expecting": {"kind": "answer", "path": body["next"]["path"], "attempt": 0}}).json()
    assert body["next"]["kind"] == "readback" and " for 2 months" in body["next"]["text"], body["next"]
    entry = body["visit"]["entries"][0]
    assert (entry["duration_days"]["value"], entry["duration_days"]["status"]) == ("2 months", "confirmed")


@pytest.mark.parametrize("lang, nothing, yes", [
    ("en", "Nothing.", "Yes, it is correct."), ("en", "No, nothing.", "Yes."),
    ("en", "Yes, everything is correct.", "Yes."),
    ("hi", "कुछ नहीं।", "हाँ, सब सही है।"), ("bn", "না, কিছু না।", "হ্যাঁ সব ঠিক আছে"),
])
def test_after_what_should_i_change_nothing_to_change_reads_the_record_back_for_a_fresh_yes(settings, lang, nothing, yes):
    # before 29 Nov this asked "What should I change?" again and again: there was no way back to the read-back
    v = at_readback(settings, lang)
    before = record(v)
    v.say({"en": "Something is wrong.", "hi": "नहीं, कुछ गलत है।", "bn": "কিছু ভুল আছে।"}[lang])
    assert v.next["kind"] == "ask_correction"
    v.body = v.c.post("/api/visit/turn", json={"lang": lang, "visit": v.body["visit"], "transcript": nothing,
                                               "source": "typed", "expecting": {"kind": "correction"}}).json()
    assert v.next["kind"] == "readback" and v.body["visit"]["confirmed_at"] is None, v.next   # read back, not saved
    assert record(v) == before and v.model_calls == ["extract"]
    assert v.next["readback_token"]
    v.say(yes)                                                  # a yes to this fresh read-back saves
    assert v.next["kind"] == "ready_to_save" and record(v) == before
