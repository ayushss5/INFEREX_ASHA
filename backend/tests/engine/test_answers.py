"""Short answers read without the model: how long someone has been unwell, whether she referred them and where, and
who the patient is. Every language, including Hindi-English and Bengali-English code-mixing."""
import pytest

from app.engine.answers import duration_answer, duration_in, facility_in, referral_status
from app.engine.identity import name_correction, parse_name_reply
from app.lang.packs import load_pack
from app.schemas import Entry, Field, Visit


def pack(code):
    return load_pack(code)


@pytest.mark.parametrize("lang, text, days", [
    ("en", "Three days.", 3), ("en", "For three days.", 3), ("en", "Since yesterday.", 1), ("en", "A week.", 7),
    ("en", "Two weeks.", 14), ("en", "He has been unwell for four days.", 4), ("en", "For the last 5 days", 5),
    ("en", "Since the day before yesterday.", 2), ("en", "about three days", 3),
    ("hi", "तीन दिन से।", 3), ("hi", "कल से।", 1), ("hi", "परसों से", 2), ("hi", "एक हफ्ते से।", 7), ("hi", "दो हफ़्ते", 14),
    ("hi", "कल शाम से", 1), ("hi", "पाँच दिन हो गए", 5),
    ("bn", "তিন দিন।", 3), ("bn", "গতকাল থেকে।", 1), ("bn", "কাল থেকে", 1), ("bn", "পরশু থেকে", 2), ("bn", "এক সপ্তাহ", 7),
    ("bn", "চার দিন ধরে", 4),
    # code-mixed
    ("hi", "3 days से", 3), ("hi", "two days से", 2), ("bn", "3 days ধরে", 3), ("bn", "one week", 7),
])
def test_a_duration_answer_is_a_number_of_days(lang, text, days):
    assert duration_answer(text, pack(lang)) == days


@pytest.mark.parametrize("lang, text", [
    ("en", "A few days."), ("en", "Two or three days."), ("en", "Since this morning?"),
    ("en", "Fever for three days and cough for two days."), ("en", "Rahul."), ("en", "Yes."),
    ("hi", "दो-तीन दिन"), ("hi", "कुछ दिन से"), ("bn", "দু-তিন দিন"), ("bn", "কয়েক দিন"),
])
def test_an_unclear_duration_is_not_a_number_of_days(lang, text):
    assert duration_answer(text, pack(lang)) is None


@pytest.mark.parametrize("lang, text", [("en", "Two months."), ("hi", "दो महीने से"), ("bn", "দুই মাস")])
def test_months_are_kept_as_months_not_asked_again(lang, text):
    # until 29 Nov a duration had to be in days, and these were asked again; now they keep their unit
    assert duration_answer(text, pack(lang)) == "2 months"


@pytest.mark.parametrize("lang, quote, days", [
    ("en", "fever for four days", 4), ("en", "since yesterday", 1), ("hi", "तीन दिन से", 3), ("bn", "তিন দিন ধরে", 3),
    ("en", "2 or 3 days", None), ("en", "for a month", "1 month"), ("hi", "दस-बारह दिन", None),
])
def test_a_quoted_duration_is_found_only_when_it_is_one_value(lang, quote, days):
    assert duration_in(quote, pack(lang)) == days


@pytest.mark.parametrize("lang, text, status", [
    ("en", "Yes.", "yes"), ("en", "Yes, I referred him.", "yes"), ("en", "I referred him to the PHC.", "yes"),
    ("en", "PHC.", "yes"), ("en", "The district hospital.", "yes"), ("en", "Yes, to the CHC.", "yes"),
    ("en", "No.", "no"), ("en", "No, I did not refer him.", "no"), ("en", "Not referred.", "no"),
    ("en", "No referral", "no"), ("en", "I didn't refer her.", "no"), ("en", "Not yet.", "no"),
    ("en", "I will refer him tomorrow.", None), ("en", "No, to the CHC.", None), ("en", "I don't know.", None),
    ("hi", "हाँ", "yes"), ("hi", "हाँ, पी एच सी भेजा", "yes"), ("hi", "रेफ़र कर दिया", "yes"),
    ("hi", "नहीं", "no"), ("hi", "नहीं, रेफ़र नहीं किया।", "no"), ("hi", "रेफ़र नहीं किया", "no"), ("hi", "नहीं भेजा", "no"),
    ("bn", "হ্যাঁ", "yes"), ("bn", "হ্যাঁ, পাঠিয়েছি", "yes"), ("bn", "পি এইচ সি-তে পাঠিয়েছি", "yes"),
    ("bn", "না", "no"), ("bn", "না, রেফার করিনি।", "no"), ("bn", "রেফার করা হয়নি", "no"),
    # code-mixed
    ("hi", "हाँ, PHC refer किया", "yes"), ("hi", "नहीं, refer नहीं किया", "no"), ("hi", "haan, refer kiya", "yes"),
    ("bn", "হ্যাঁ, CHC তে refer করেছি", "yes"), ("bn", "না, refer করিনি", "no"),
])
def test_referral_status(lang, text, status):
    assert referral_status(text, pack(lang)) == status


@pytest.mark.parametrize("lang, text, place", [
    ("en", "PHC.", "PHC"), ("en", "The district hospital.", "District hospital"), ("en", "sub-centre", "Sub-centre"),
    ("en", "Medical college", "Medical college"), ("en", "PHC or CHC", None), ("en", "Apollo clinic", None),
    ("hi", "पी एच सी", "PHC"), ("hi", "जिला अस्पताल में", "जिला अस्पताल"), ("bn", "সি এইচ সি-তে", "CHC"),
    ("bn", "জেলা হাসপাতালে", "জেলা হাসপাতাল"),
])
def test_a_facility_from_the_list(lang, text, place):
    assert facility_in(text, pack(lang)) == place


def visit(lang, name=None, relation=None, patient=None, entries=1):
    sick = [Entry(type="sick_referral",
                  person_name=Field(value=name, evidence=name, status="confirmed") if name else Field(),
                  relation=Field(value=relation, evidence=relation, status="confirmed") if relation else Field(),
                  patient_name=Field(value=patient, evidence=patient, status="confirmed") if patient else Field(),
                  symptoms=Field(value="fever", evidence="fever", status="confirmed"))
            for _ in range(entries)]
    return Visit(worker_id="w", language=lang, village=Field(value="Rampur"), entries=sick, transcript=["report"])


@pytest.mark.parametrize("lang, text, reply", [
    ("en", "Rahul.", ("Rahul", None)), ("en", "rahul", ("rahul", None)), ("en", "The patient's name is Rahul.", ("Rahul", None)),
    ("en", "His name is Rahul Das.", ("Rahul Das", None)), ("en", "Ramesh ji", ("Ramesh ji", None)),
    ("en", "My son Rahul.", ("Rahul", "son")), ("en", "My mother Sita.", ("Sita", "mother")),
    ("en", "My wife Priya.", ("Priya", "wife")), ("en", "My father Amit.", ("Amit", "father")),
    ("en", "Rahul, my brother.", ("Rahul", "brother")), ("en", "My sister Pooja", ("Pooja", "sister")),
    ("en", "My daughter in law Rekha", ("Rekha", "daughter_in_law")),
    ("hi", "राहुल।", ("राहुल", None)), ("hi", "उसका नाम राहुल है।", ("राहुल", None)), ("hi", "रमेश जी", ("रमेश जी", None)),
    ("hi", "मेरी माँ सीता।", ("सीता", "mother")), ("hi", "मेरा बेटा राहुल", ("राहुल", "son")),
    ("hi", "मेरा भाई राहुल", ("राहुल", "brother")), ("hi", "राहुल, मेरा भाई", ("राहुल", "brother")),
    ("bn", "রাহুল।", ("রাহুল", None)), ("bn", "ওর নাম রাহুল।", ("রাহুল", None)), ("bn", "রহিম ভাই", ("রহিম ভাই", None)),
    ("bn", "আমার মা সীতা।", ("সীতা", "mother")), ("bn", "আমার ভাই রাহুল।", ("রাহুল", "brother")),
    # code-mixed
    ("hi", "Rahul", ("Rahul", None)), ("hi", "patient का नाम Rahul है", ("Rahul", None)), ("hi", "मेरी mother Sita", ("Sita", "mother")),
    ("bn", "Rahul", ("Rahul", None)), ("bn", "patient এর নাম Rahul", ("Rahul", None)), ("bn", "আমার mother Sita", ("Sita", "mother")),
])
def test_a_name_reply_and_the_relation_it_states(lang, text, reply):
    assert parse_name_reply(visit(lang), visit(lang).entries[0], text, pack(lang), pack(lang).lexicon.own_possessives) == reply


@pytest.mark.parametrize("lang, text", [
    ("en", "Yes."), ("en", "I don't know."), ("en", "Fever."), ("en", "Rampur."), ("en", "PHC."), ("en", "Three days."),
    ("en", "Ramesh ji's son."), ("en", "His son Rahul."), ("en", "Someone in the house."), ("en", "The patient."),
    ("en", "Rahul is 30 years old."), ("en", "Who?"),
    ("hi", "हाँ"), ("hi", "पता नहीं"), ("hi", "बुखार"), ("hi", "उनका बेटा राहुल"), ("hi", "घर में कोई"), ("hi", "मरीज़"),
    ("bn", "হ্যাঁ"), ("bn", "জানি না"), ("bn", "জ্বর"), ("bn", "ওঁর ছেলে রাহুল"), ("bn", "বাড়িতে কেউ"), ("bn", "ভাই"),
])
def test_not_a_name_reply(lang, text):
    assert parse_name_reply(visit(lang), visit(lang).entries[0], text, pack(lang), pack(lang).lexicon.own_possessives) is None


@pytest.mark.parametrize("lang, before, text, after", [
    ("en", "Rahul", "Sorry, I meant Rohit.", "Rohit"), ("en", "Rahul", "Not Rahul, Rohit.", "Rohit"),
    ("en", "Rahul", "The name is Rohit.", "Rohit"), ("en", "Rahul", "Rohit, not Rahul.", "Rohit"),
    ("hi", "राहुल", "माफ़ कीजिए, नाम रोहित है।", "रोहित"), ("hi", "राहुल", "राहुल नहीं, रोहित।", "रोहित"),
    ("bn", "রাহুল", "দুঃখিত, নাম রোহিত।", "রোহিত"), ("bn", "রাহুল", "রাহুল না, রোহিত।", "রোহিত"),
])
def test_a_name_correction_renames_the_same_patient(lang, before, text, after):
    v = visit(lang, name=before, relation="self")
    ops = name_correction(v, text, pack(lang))
    assert [(op.path.split("/")[-1], op.value) for op in ops] == [("person_name", after), ("relation", "self")]
    assert all(op.path.startswith(f"entries/{v.entries[0].id}/") for op in ops)


@pytest.mark.parametrize("lang, text", [
    ("en", "Sorry, I meant thirty."), ("en", "Sorry, I meant PHC."), ("en", "sorry i meant rohit"), ("en", "Rahul."),
    ("en", "Sorry, I meant fever."), ("en", "Sorry, I meant Rampur."), ("en", "Sorry, Thursday."),
    ("hi", "माफ़ कीजिए, उम्र तीस है"),
])
def test_not_a_name_correction(lang, text):
    assert name_correction(visit(lang, name="Rahul", relation="self"), text, pack(lang)) is None


def test_without_the_old_name_two_patients_are_not_guessed_between():
    v = visit("en", name="Ramesh ji", relation="son", patient="Rahul", entries=2)
    v.entries[1].patient_name = Field(value="Priya", evidence="Priya", status="confirmed")
    assert name_correction(v, "Sorry, I meant Rohit.", pack("en")) is None
    ops = name_correction(v, "Not Priya, Pooja.", pack("en"))
    assert [(op.path, op.value) for op in ops] == [(f"entries/{v.entries[1].id}/patient_name", "Pooja")]


# --- a read-back correction of one number, read without the model ---

from app.engine.turn import explicit_numeric_correction  # noqa: E402


def readback_visit(lang, houses=8, ages=(7,), names=("Rahul",)):
    entries = [Entry(type="sick_referral", person_name=Field(value=n, evidence=n, status="confirmed"),
                     relation=Field(value="self", evidence=n, status="confirmed"),
                     age_years=Field(value=a, evidence=str(a), status="confirmed"),
                     symptoms=Field(value="fever", evidence="fever", status="confirmed"),
                     duration_days=Field(value=2, evidence="2", status="confirmed"))
               for n, a in zip(names, ages)]
    return Visit(worker_id="w", language=lang, village=Field(value="Rampur", status="confirmed"),
                 households_visited=Field(value=houses, evidence=str(houses), status="confirmed"), entries=entries,
                 transcript=["report"])


@pytest.mark.parametrize("lang, text, field, value", [
    ("hi", "नहीं, घर नौ थे", "households_visited", 9), ("hi", "घर नौ थे", "households_visited", 9),
    ("hi", "नहीं, नौ घर थे", "households_visited", 9), ("hi", "आठ नहीं, नौ घर थे", "households_visited", 9),
    ("hi", "मैंने नौ घर देखे", "households_visited", 9), ("hi", "घर आठ नहीं नौ थे", "households_visited", 9),
    ("hi", "उम्र आठ साल है", "age_years", 8), ("hi", "नहीं, तीन दिन से", "duration_days", 3),
    ("en", "No, I visited nine houses.", "households_visited", 9), ("en", "Nine houses, not eight.", "households_visited", 9),
    ("en", "Not eight houses, nine.", "households_visited", 9), ("en", "Yes, but he is eight years old.", "age_years", 8),
    ("en", "No, three days.", "duration_days", 3),
    ("bn", "না, বাড়ি নয়টা ছিল", "households_visited", 9), ("bn", "নয়টা বাড়ি", "households_visited", 9),
    ("bn", "হ্যাঁ, কিন্তু বয়স আট বছর", "age_years", 8), ("bn", "না, তিন দিন ধরে", "duration_days", 3),
])
def test_a_one_number_correction_at_the_read_back(lang, text, field, value):
    v = readback_visit(lang)
    op = explicit_numeric_correction(v, text, pack(lang))
    assert op is not None and op.value == value
    assert op.path == (field if field == "households_visited" else f"entries/{v.entries[0].id}/{field}")


@pytest.mark.parametrize("lang, text", [
    ("hi", "आठ या नौ घर"), ("hi", "घर नौ नहीं थे"), ("hi", "नौ"), ("hi", "घर नौ थे और उम्र आठ साल"),
    ("hi", "नहीं, घर आठ थे"), ("hi", "क्या घर नौ थे?"), ("hi", "उम्र नौ महीने"), ("hi", "शायद नौ घर"),
    ("en", "Nine or ten houses."), ("en", "Not nine houses."), ("en", "No."), ("en", "Nine."), ("en", "Yes."),
    ("en", "The age is two weeks."), ("en", "Ten houses and he is eight years old."),
    ("bn", "নয় না দশটা বাড়ি"), ("bn", "না"),
])
def test_an_unclear_or_unsupported_number_correction_is_left_to_the_model(lang, text):
    assert explicit_numeric_correction(readback_visit(lang), text, pack(lang)) is None


def test_with_two_patients_the_reply_must_say_whose_age():
    v = readback_visit("en", ages=(7, 30), names=("Rahul", "Priya"))
    assert explicit_numeric_correction(v, "He is eight years old.", pack("en")) is None
    op = explicit_numeric_correction(v, "Priya is thirty two years old.", pack("en"))
    assert op is not None and (op.path, op.value) == (f"entries/{v.entries[1].id}/age_years", 32)
