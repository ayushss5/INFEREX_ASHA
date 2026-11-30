"""Programme-aware questioning: required facts come from the verified knowledge file, one question at a time, in the
worker's language. Nothing outside the file is required, and a general household visit is never forced into a
programme."""
import json
from pathlib import Path

import pytest

from app.engine.planner import plan_next
from app.engine.validate import validate_visit
from app.knowledge import PROGRAMS, SOURCES, required_for
from app.schemas import ENTRY_FIELDS, REQUIRED, Entry, Field, Visit

KNOWLEDGE = json.loads((Path(__file__).parents[2] / "app/knowledge/programs.json").read_text(encoding="utf-8"))


def f(value, evidence=None, source="extracted", confidence=0.95):
    return Field(value=value, evidence=evidence if evidence is not None else str(value), source=source, confidence=confidence)


def visit(lang, said, *entries):
    return Visit(worker_id="w", language=lang, village=Field(value="Rampur", source="picker"),
                 households_visited=Field(value=1, source="picker"), entries=list(entries), transcript=[said])


def test_every_rule_names_an_official_source_and_known_fields():
    assert KNOWLEDGE["verified"] == "2026-11-28"
    for program in PROGRAMS:
        assert program["entry_type"] in REQUIRED
        assert REQUIRED[program["entry_type"]] == program["required_fields"]
        for name in program["required_fields"] + program["optional_fields"]:
            assert name in ENTRY_FIELDS, name
        for spec in program["fields"].values():
            if "basis" in spec:
                assert spec["basis"]["source"] in SOURCES and spec["basis"]["quote"]
        for rule in program["require_if"]:
            assert rule["basis"]["source"] in SOURCES
    for source in SOURCES.values():
        assert source["url"].startswith("https://") and any(d in source["url"] for d in ("gov.in", "nhsrcindia.org"))


def test_a_reported_problem_makes_the_referral_required_otherwise_not():
    entry = Entry(type="pregnancy", person_name=f("सीता"), pregnancy_month=f(5, "पाँच महीने"), anc_checkups=f(2, "दो जाँच"))
    assert "referred_to" not in required_for(entry)
    entry.symptoms = f("खून आना")
    assert "referred_to" in required_for(entry)


def test_pregnancy_asks_the_missing_fact_in_order(hi):
    said = "आज रामपुर में 1 घर गई। सीता को पाँच महीने का गर्भ है।"
    v = validate_visit(visit("hi", said, Entry(type="pregnancy", person_name=f("सीता"), pregnancy_month=f(5, "पाँच महीने"))), hi)
    step = plan_next(v, hi, None, None)
    assert step.path.endswith("/anc_checkups") and step.text == "सीता की अब तक कितनी प्रसव-पूर्व जाँचें (ANC) हुई हैं?"


def test_unnamed_beneficiaries_are_asked_for_by_role(hi, bn, en):
    for pack, kind, text in ((hi, "newborn", "बच्चे की माँ का नाम क्या है?"), (bn, "pregnancy", "গর্ভবতী মহিলার নাম কী?"),
                             (en, "child", "What is the child's name?")):
        v = validate_visit(visit(pack.code, "x", Entry(type=kind)), pack)
        step = plan_next(v, pack, None, None)
        assert step.path.endswith("/person_name") and step.text == text


def test_newborn_choices_are_checked_against_her_words(hi):
    said = "रेखा के बच्चे का जन्म चार दिन पहले अस्पताल में हुआ, हाँ माँ का दूध पी रहा है।"
    entry = Entry(type="newborn", person_name=f("रेखा"), baby_age_days=f(4, "चार दिन"), delivery_place=f("facility", "अस्पताल में"),
                  breastfeeding=f("yes", "हाँ माँ का दूध पी रहा है"))
    v = validate_visit(visit("hi", said, entry), hi)
    e = v.entries[0]
    assert (e.delivery_place.value, e.delivery_place.status) == ("facility", "confirmed")
    assert (e.breastfeeding.value, e.breastfeeding.status) == ("yes", "confirmed")
    step = plan_next(v, hi, None, None)
    assert step.kind == "readback"
    assert "रेखा का बच्चा 4 दिन का है।" in step.text and "जन्म अस्पताल में हुआ।" in step.text
    assert "बच्चा माँ का दूध पी रहा है।" in step.text


def test_a_choice_her_words_do_not_support_is_asked(hi):
    entry = Entry(type="newborn", person_name=f("रेखा"), baby_age_days=f(4, "चार दिन"), delivery_place=f("home", "चार दिन"),
                  breastfeeding=f("yes", "हाँ"))
    v = validate_visit(visit("hi", "रेखा का बच्चा चार दिन का है, हाँ", entry), hi)
    assert v.entries[0].delivery_place.status == "needs_check"
    assert plan_next(v, hi, None, None).path.endswith("/delivery_place")


def test_a_word_for_a_choice_is_turned_into_its_code(bn):
    entry = Entry(type="newborn", person_name=f("রিনা"), delivery_place=f("বাড়িতে", "বাড়িতে"))
    v = validate_visit(visit("bn", "রিনার বাচ্চা বাড়িতে হয়েছে", entry), bn)
    assert v.entries[0].delivery_place.value == "home"


def test_a_newborn_older_than_42_days_is_out_of_range(hi):
    entry = Entry(type="newborn", person_name=f("रेखा"), baby_age_days=f(50, "पचास दिन"))
    v = validate_visit(visit("hi", "रेखा का बच्चा पचास दिन का है", entry), hi)
    assert v.entries[0].baby_age_days.status == "needs_check"


def test_young_child_read_back_in_three_languages(hi, bn, en):
    cases = ((hi, "मोहन छह महीने का है, हाँ सारे टीके लगे हैं", "छह महीने", "हाँ सारे टीके लगे हैं",
              ["मोहन की उम्र 6 महीने है।", "उम्र के हिसाब से सारे टीके लग चुके हैं।"]),
             (bn, "মোহনের বয়স ছয় মাস, হ্যাঁ সব টিকা হয়েছে", "ছয় মাস", "হ্যাঁ সব টিকা হয়েছে",
              ["মোহন-এর বয়স 6 মাস।", "বয়স অনুযায়ী সব টিকা হয়ে গেছে।"]),
             (en, "Mohan is six months old and no, not all vaccines are done", "six months", "no, not all vaccines",
              ["Mohan is 6 months old.", "Not all vaccines due for this age are done."]))
    for pack, said, age_ev, imm_ev, expected in cases:
        imm = "yes" if pack.code != "en" else "no"
        entry = Entry(type="child", person_name=f("मोहन" if pack.code == "hi" else "মোহন" if pack.code == "bn" else "Mohan"),
                      child_age_months=f(6, age_ev), immunization_up_to_date=f(imm, imm_ev))
        step = plan_next(validate_visit(visit(pack.code, said, entry), pack), pack, None, None)
        assert step.kind == "readback", (pack.code, step)
        for sentence in expected:
            assert sentence in step.text, (pack.code, step.text)


def test_a_danger_sign_in_pregnancy_leads_to_the_referral_question(en):
    said = "Sita is five months pregnant, two check-ups done, she has bleeding."
    entry = Entry(type="pregnancy", person_name=f("Sita"), pregnancy_month=f(5, "five months"), anc_checkups=f(2, "two check-ups"),
                  symptoms=f("bleeding"))
    step = plan_next(validate_visit(visit("en", said, entry), en), en, None, None)
    assert step.path.endswith("/referred_to")


def test_a_general_household_visit_is_not_forced_into_a_programme(en):
    v = validate_visit(visit("en", "I visited Anjali at home.", Entry(type="home_visit", person_name=f("Anjali"))), en)
    step = plan_next(v, en, None, None)
    assert step.path == "illness_reported"
    for word in ("pregnan", "vaccine", "breastfeed", "days old"):
        assert word not in step.text.lower()


@pytest.mark.parametrize("lang", ["hi", "bn", "en"])
def test_every_programme_question_and_read_back_has_a_reviewed_template(lang, hi, bn, en):
    pack = {"hi": hi, "bn": bn, "en": en}[lang]
    for program in PROGRAMS:
        assert f"entry.{program['entry_type']}" in pack.ui
        assert f"ask.person_name.{program['entry_type']}" in pack.prompts
        for name in program["required_fields"]:
            if name != "person_name":
                assert f"ask.{name}" in pack.prompts, (lang, name)
                assert f"field.{name}" in pack.ui, (lang, name)


def test_an_unsupported_self_on_a_programme_visit_is_dropped_not_confirmed_or_left_dangling(en):
    # real Gemma: "a pregnant woman, Sunita" -> relation self with no words saying so; relation is optional here, so a
    # needs-check value would never be asked and would leave "Some details still need checking" in every read-back
    said = "I visited a pregnant woman, Sunita. She is five months pregnant and had two check-ups."
    entry = Entry(type="pregnancy", person_name=f("Sunita"), relation=f("self", "a pregnant woman, Sunita"),
                  pregnancy_month=f(5, "five months"), anc_checkups=f(2, "two check-ups"))
    v = validate_visit(visit("en", said, entry), en)
    assert v.entries[0].relation.value is None
    step = plan_next(v, en, None, None)
    assert step.kind == "readback" and "need checking" not in step.text and "Sunita is 5 months pregnant." in step.text


def test_a_stated_relation_on_a_programme_visit_is_kept(hi):
    said = "रमेश जी की पत्नी को पाँच महीने का गर्भ है, दो जाँच हुई हैं।"
    entry = Entry(type="pregnancy", person_name=f("रमेश जी"), relation=f("wife", "पत्नी"), pregnancy_month=f(5, "पाँच महीने"),
                  anc_checkups=f(2, "दो जाँच"))
    v = validate_visit(visit("hi", said, entry), hi)
    assert (v.entries[0].relation.value, v.entries[0].relation.status) == ("wife", "confirmed")
    assert "रमेश जी की पत्नी को 5 महीने का गर्भ है।" in plan_next(v, hi, None, None).text
