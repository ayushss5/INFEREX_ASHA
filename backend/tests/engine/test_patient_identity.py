"""Who is sick must be established, never assumed: an unsupported relation stays unresolved and is asked about first."""
import pytest

from app.engine.planner import plan_next
from app.engine.turn import interpret_turn_rules
from app.engine.validate import is_complete, missing_or_uncertain, validate_visit
from app.schemas import Entry, Field, Visit

BN_SAID = "আজ সোনারপুরে বারোটা বাড়ি গেলাম রহিম ভাইয়ের মেজের তিন দিন ধরে জ্বর পি এইচ সি তে পাঠিয়েছি"
HI_SAID = "आज रामपुर में बारह घर गई रमेश जी के मेजर को तीन दिन से बुखार है पी एच सी भेजा"


def said(value, evidence, conf=0.95):
    return Field(value=value, evidence=evidence, confidence=conf, source="extracted")


def bn_visit(relation=None, relation_ev=None):
    """A Gemma-style extraction (shortest quotes) of a report whose relation word was misheard ("মেজের")."""
    sick = Entry(type="sick_referral", person_name=said("রহিম ভাই", "রহিম ভাইয়ের"),
                 relation=said(relation, relation_ev, 0.7) if relation else Field(),
                 symptoms=said("জ্বর", "জ্বর"), duration_days=said(3, "তিন দিন ধরে"), referred_to=said("PHC", "পি এইচ সি"))
    return validate_visit(Visit(worker_id="demo-asha-3", language="bn", transcript=[BN_SAID], entries=[sick],
                                village=said("সোনারপুর", "সোনারপুরে"), households_visited=said(12, "বারোটা বাড়ি")), load("bn"))


def hi_visit(relation=None, relation_ev=None):
    sick = Entry(type="sick_referral", person_name=said("रमेश जी", "रमेश जी"),
                 relation=said(relation, relation_ev, 0.7) if relation else Field(),
                 symptoms=said("बुखार", "बुखार"), duration_days=said(3, "तीन दिन"), referred_to=said("PHC", "पी एच सी"))
    return validate_visit(Visit(worker_id="demo-asha-1", language="hi", transcript=[HI_SAID], entries=[sick],
                                village=said("रामपुर", "रामपुर"), households_visited=said(12, "बारह घर")), load("hi"))


def load(code):
    from app.lang.packs import load_pack
    return load_pack(code)


def rel_path(v):
    return f"entries/{v.entries[0].id}/relation"


def test_an_unsupported_relation_is_left_unresolved_not_swapped_for_another():
    v = bn_visit("nephew", "মেজের")   # what Gemma returned in the integration test
    assert v.entries[0].relation.value is None
    assert v.entries[0].relation.status == "missing"
    assert missing_or_uncertain(v)[0] == rel_path(v)


@pytest.mark.parametrize("relation, evidence", [("nephew", "মেজের"), (None, None)])
def test_bengali_asks_who_is_sick_instead_of_taking_rahim_as_the_patient(bn, relation, evidence):
    v = bn_visit(relation, evidence)
    nxt = plan_next(v, bn, None, None)
    assert nxt.kind == "ask" and nxt.path == rel_path(v)
    assert nxt.text == "অসুস্থ কি রহিম ভাই নিজে, নাকি ওঁর পরিবারের অন্য কেউ? অন্য কেউ হলে, রহিম ভাই-এর সঙ্গে তাঁর সম্পর্ক কী?"


def test_hindi_asks_who_is_sick_when_the_relation_word_was_misheard(hi):
    v = hi_visit()
    nxt = plan_next(v, hi, None, None)
    assert nxt.path == rel_path(v)
    assert nxt.text == "क्या बीमार रमेश जी खुद हैं, या उनके परिवार का कोई और? कोई और हो, तो रमेश जी से उनका क्या रिश्ता है?"


def test_the_age_is_never_asked_before_the_patient_is_known(hi, bn):
    for v in (hi_visit(), bn_visit("nephew", "মেজের")):
        pending = missing_or_uncertain(v)
        assert pending.index(rel_path(v)) < pending.index(f"entries/{v.entries[0].id}/age_years")


def test_a_supported_relation_needs_no_identity_question(hi):
    sick = Entry(type="sick_referral", person_name=said("रमेश जी", "रमेश जी"), relation=said("son", "बेटे"),
                 symptoms=said("बुखार", "बुखार"), referred_to=said("PHC", "पी एच सी"))
    v = validate_visit(Visit(worker_id="demo-asha-1", language="hi", entries=[sick], village=said("रामपुर", "रामपुर"),
                             households_visited=said(12, "बारह घर"),
                             transcript=["आज रामपुर में बारह घर गई रमेश जी के बेटे को बुखार है पी एच सी भेजा"]), hi)
    # no question about who is ill; the next one (how long, as no duration was said) names the son
    assert plan_next(v, hi, None, None).text == "रमेश जी के बेटे को बीमार हुए कितना समय हो गया?"


def test_a_relation_given_as_a_word_is_stored_as_its_code(bn):
    v = bn_visit("মেয়ে", "মেয়ের")   # Bengali word instead of the code, in its inflected form
    v.transcript = [BN_SAID.replace("মেজের", "মেয়ের")]
    v = validate_visit(v, bn)
    assert (v.entries[0].relation.value, v.entries[0].relation.status) == ("daughter", "confirmed")


def test_a_relation_the_quote_does_not_support_is_not_confirmed(bn):
    v = bn_visit("son", "মেজের")
    assert v.entries[0].relation.status == "needs_check"
    assert missing_or_uncertain(v)[0] == rel_path(v)


def answer(pack, v, utterance):
    expecting = {"kind": "answer", "path": rel_path(v), "attempt": 0}
    return interpret_turn_rules(v, utterance, expecting, pack)


@pytest.mark.parametrize("lang, utterance, code", [
    ("hi", "उनका बेटा", "son"), ("hi", "उनकी बेटी", "daughter"), ("hi", "खुद", "self"),
    ("bn", "ওঁর মেয়ে", "daughter"), ("bn", "নিজে", "self"), ("bn", "ওঁর ছেলে", "son"),
])
def test_identity_answers_are_read_as_relation_codes(lang, utterance, code):
    pack = load(lang)
    v = hi_visit() if lang == "hi" else bn_visit()
    result = answer(pack, v, utterance)
    assert result.intent == "answer" and result.ops[0].value == code


@pytest.mark.parametrize("lang, utterance", [("hi", "बेटा या बेटी"), ("hi", "सात साल"), ("bn", "সাত বছর"), ("bn", "কাল বৃষ্টি হয়েছিল")])
def test_unclear_identity_answers_are_not_guessed(lang, utterance):
    pack = load(lang)
    v = hi_visit() if lang == "hi" else bn_visit()
    assert answer(pack, v, utterance).intent == "unclear"


def with_relation(v, value, source="clarified", evidence=None):
    v = v.model_copy(deep=True)
    v.entries[0].relation = Field(value=value, evidence=evidence, source=source)
    if evidence:
        v.transcript.append(evidence)
    return v


def test_once_known_the_patient_is_named_correctly_in_the_next_question(hi, bn):
    v = validate_visit(with_relation(hi_visit(), "son", evidence="उनका बेटा"), hi)
    assert plan_next(v, hi, None, None).text == "रमेश जी के बेटे की उम्र कितनी है?"
    v = validate_visit(with_relation(bn_visit(), "daughter", evidence="ওঁর মেয়ে"), bn)
    assert plan_next(v, bn, None, None).text == "রহিম ভাই-এর মেয়ের বয়স কত?"


def test_when_the_named_person_is_the_patient(hi, bn):
    v = validate_visit(with_relation(hi_visit(), "self", evidence="खुद"), hi)
    assert plan_next(v, hi, None, None).text == "रमेश जी की उम्र कितनी है?"
    v = validate_visit(with_relation(bn_visit(), "self", evidence="নিজে"), bn)
    assert plan_next(v, bn, None, None).text == "রহিম ভাই-এর বয়স কত?"


def test_when_she_does_not_know_who_is_sick_no_question_about_the_patient_is_asked(hi, bn):
    # approved: skip the age and every other question that names the patient; the read-back says "the patient in
    # X's family", never X as the patient
    v = validate_visit(with_relation(hi_visit(), None, source="picker"), hi)
    nxt = plan_next(v, hi, None, None)
    assert nxt.kind == "readback"
    assert "रमेश जी के परिवार के मरीज़ को 3 दिन से बुखार है और उन्हें PHC भेजा।" in nxt.text and "उम्र" not in nxt.text
    v = validate_visit(with_relation(bn_visit(), None, source="picker"), bn)
    nxt = plan_next(v, bn, None, None)
    assert nxt.kind == "readback"
    assert "রহিম ভাই-এর পরিবারের রোগীর 3 দিন ধরে জ্বর এবং PHC-তে পাঠানো হয়েছে।" in nxt.text and "বয়স" not in nxt.text


def test_an_unknown_patient_also_skips_the_symptom_and_referral_questions(hi):
    v = hi_visit()
    v.entries[0].symptoms, v.entries[0].referred_to = Field(), Field()
    v = validate_visit(with_relation(v, None, source="picker"), hi)
    assert missing_or_uncertain(v) == []
    assert plan_next(v, hi, None, None).kind == "readback"


def test_an_unknown_patient_leaves_the_record_incomplete_and_flagged_for_the_supervisor(hi):
    from app.orm import flagged_fields
    v = validate_visit(with_relation(hi_visit(), None, source="picker"), hi)
    assert is_complete(v) is False
    assert {"relation", "age_years"} <= set(flagged_fields(v, v.entries[0]))


def test_an_unresolved_relation_keeps_the_record_incomplete_and_flagged():
    from app.orm import flagged_fields, needs_attention
    v = bn_visit("nephew", "মেজের")
    assert is_complete(v) is False
    assert "relation" in flagged_fields(v, v.entries[0]) and needs_attention(v, v.entries[0]) is True


def test_any_flagged_field_needs_the_supervisors_attention(hi):
    from app.orm import flagged_fields, needs_attention
    v = validate_visit(with_relation(hi_visit(), "son", evidence="उनका बेटा"), hi)
    v.entries[0].age_years = Field(value=7, evidence="सात साल", source="clarified")
    v.transcript.append("सात साल")
    v = validate_visit(v, hi)
    assert flagged_fields(v, v.entries[0]) == [] and needs_attention(v, v.entries[0]) is False
    v.entries[0].duration_days = Field(value=3, evidence="तीन दिन", status="needs_check", source="extracted")  # not required
    assert flagged_fields(v, v.entries[0]) == ["duration_days"] and needs_attention(v, v.entries[0]) is True
