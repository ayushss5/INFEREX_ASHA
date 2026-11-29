"""How long someone has been unwell, as she said it (engine/answers.py), 29 Nov 2026.

A duration is an exact number of days only when she counts days or weeks ("three days", "two weeks", "since
yesterday"): then the value is an int, as in every record saved before. Anything else keeps its own unit as a canonical
string and is never converted: a month is not 30 days, a year is not 365, twelve hours are not zero days.
"""

import pytest

from app.engine.answers import duration_answer, duration_in, duration_text
from app.lang.normalize import normalize
from app.lang.packs import load_pack

en, hi, bn = load_pack("en"), load_pack("hi"), load_pack("bn")
PACKS = {"en": en, "hi": hi, "bn": bn}

ANSWERS = {
    "en": [("Three days.", 3), ("Since yesterday.", 1), ("Since this morning.", "under 1 day"), ("Twelve hours.", "12 hours"),
           ("One week.", 7), ("Two weeks.", 14), ("One month.", "1 month"), ("Two months.", "2 months"),
           ("Six months.", "6 months"), ("One year.", "1 year"), ("Two years.", "2 years"),
           ("One and a half months.", "1.5 months"), ("Two months and three days.", "2 months 3 days"), ("3 days", 3),
           ("A month.", "1 month"), ("An hour.", "1 hour"), ("Two and a half years.", "2.5 years"), ("For 2 hours.", "2 hours"),
           ("Half a month.", "0.5 months"), ("It has been two months.", "2 months"), ("A week and two days.", 9),
           ("For seven months now.", "7 months")],
    "hi": [("तीन दिन से।", 3), ("कल से।", 1), ("आज सुबह से।", "under 1 day"), ("बारह घंटे से।", "12 hours"),
           ("एक हफ्ते से।", 7), ("दो सप्ताह से।", 14), ("एक महीने से।", "1 month"), ("छह महीने से।", "6 months"),
           ("एक साल से।", "1 year"), ("डेढ़ महीने से।", "1.5 months"), ("ढाई साल से।", "2.5 years"), ("३ दिन से।", 3),
           ("2 months से", "2 months"), ("साढ़े तीन महीने से", "3.5 months"), ("दो महीने और तीन दिन से", "2 months 3 days"),
           ("पाांच दिन", 5),                       # speech recognition doubled the vowel sign (manual test, 29 Nov)
           ("फाइव डेज़", 5), ("तीन weeks से", 21)],
    "bn": [("তিন দিন ধরে।", 3), ("গতকাল থেকে।", 1), ("আজ সকাল থেকে।", "under 1 day"), ("বারো ঘণ্টা ধরে।", "12 hours"),
           ("এক সপ্তাহ ধরে।", 7), ("দুই সপ্তাহ ধরে।", 14), ("এক মাস ধরে।", "1 month"), ("ছয় মাস ধরে।", "6 months"),
           ("এক বছর ধরে।", "1 year"), ("দেড় মাস ধরে।", "1.5 months"), ("আড়াই বছর ধরে।", "2.5 years"), ("৩ দিন ধরে।", 3),
           ("পাঁচ মাস", "5 months"), ("ফাইভ মান্থস", "5 months"),   # the manual test's two replies, as transcribed
           ("2 months ধরে", "2 months"), ("সাড়ে তিন মাস ধরে", "3.5 months"), ("দুই মাস তিন দিন ধরে", "2 months 3 days")],
}
# not one exact duration: never a value; the question is asked again
VAGUE = {
    "en": ["A few days.", "Two or three weeks.", "A long time.", "Many days.", "Some months.", "Five.", "Since Monday.",
           "Three days or a week.", "Not two months."],
    "hi": ["दो-तीन हफ्ते से।", "कुछ दिनों से।", "बहुत दिनों से।", "काफी समय से।", "पाँच।", "दो महीने नहीं।"],
    "bn": ["দুই তিন সপ্তাহ ধরে।", "কয়েক দিন ধরে।", "অনেক দিন ধরে।", "পাঁচ।"],
}


@pytest.mark.parametrize("lang, text, value", [(l, t, v) for l, cases in ANSWERS.items() for t, v in cases])
def test_a_duration_answer_keeps_its_own_unit(lang, text, value):
    assert duration_answer(text, PACKS[lang]) == value


@pytest.mark.parametrize("lang, text", [(l, t) for l, texts in VAGUE.items() for t in texts])
def test_a_vague_ambiguous_or_unitless_answer_is_not_a_duration(lang, text):
    assert duration_answer(text, PACKS[lang]) is None


@pytest.mark.parametrize("lang, text, value", [("en", "Maybe one month.", "1 month"), ("en", "Around six months.", "6 months"),
                                               ("hi", "शायद एक महीने से", "1 month"), ("bn", "প্রায় ছয় মাস ধরে", "6 months")])
def test_an_unsure_duration_is_read_and_left_for_validation_to_ask_about(lang, text, value):
    assert duration_answer(text, PACKS[lang]) == value   # validate.hedged() then asks her to be sure


@pytest.mark.parametrize("lang, quote, value", [
    ("en", "Rahul is 20 years old and has been unwell for two months.", "2 months"),   # the age is not the duration
    ("en", "a fever for four days", 4),
    ("hi", "राहुल 20 साल का है और दो महीने से बीमार है", "2 months"),
    ("hi", "उम्र 20 साल, तीन दिन से बुखार", 3),
    ("bn", "রাহুলের বয়স 20 বছর, দুই মাস ধরে জ্বর", "2 months"),
])
def test_an_age_in_years_is_never_read_as_the_duration(lang, quote, value):
    assert duration_in(quote, PACKS[lang]) == value


@pytest.mark.parametrize("lang, quote", [("en", "He is 20 years old"), ("hi", "उम्र 20 साल"), ("hi", "20 साल का"),
                                         ("bn", "বয়স 20 বছর"), ("en", "fever for 3 days and cough for 2 months")])
def test_a_quote_with_no_duration_or_two_different_ones_states_none(lang, quote):
    assert duration_in(quote, PACKS[lang]) is None


@pytest.mark.parametrize("value, lang, text", [
    (3, "en", "3 days"), (1, "en", "1 day"), ("2 months", "en", "2 months"), ("1 month", "en", "1 month"),
    ("1.5 months", "en", "one and a half months"), ("1.5 months", "hi", "डेढ़ महीने"), ("2.5 years", "bn", "আড়াই বছর"),
    ("3.5 months", "hi", "साढ़े 3 महीने"), ("0.5 months", "en", "half a month"), ("12 hours", "hi", "12 घंटे"),
    ("2 months 3 days", "en", "2 months and 3 days"), ("2 months 3 days", "bn", "2 মাস 3 দিন"),
    ("under 1 day", "hi", "आज से"), ("under 1 day", "en", "since today"), (None, "en", ""),
])
def test_a_duration_is_said_in_the_workers_language(value, lang, text):
    assert duration_text(value, PACKS[lang]) == text


def test_a_doubled_vowel_sign_from_speech_recognition_is_read_as_one():
    assert normalize("पाांच", hi) == normalize("पांच", hi) == "5"


def test_a_doubled_vowel_sign_is_undone_only_for_number_words_never_for_a_name():
    # real Gemma 4 once returned "রমেেশ" for "রমেশের": undoing the repeat for every word let that misspelling pass as
    # her words, so the name was confirmed and read back misspelled (29 Nov, after the first version of this fix)
    from app.lang.normalize import contains
    assert normalize("রমেেশ", bn) != normalize("রমেশ", bn)
    assert not contains("আজ রামপুরে 5 বাড়ি গেছি। রমেশের ছেলের 3 দিন ধরে জ্বর।", "রমেেশ", bn)
    assert normalize("पाांच दिन", hi) == "5 दिन"
