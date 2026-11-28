"""Text preparation: what the voice is actually asked to say."""
import pytest

from tts.text import NothingToSpeak, prepare, spell_numbers, split_sentences


def test_sentences_split_at_the_danda_and_question_mark():
    assert split_sentences("आपने रामपुर में 12 घर देखे। क्या सब सही है?", "hi") == [
        "आपने रामपुर में 12 घर देखे।", "क्या सब सही है?"]


def test_numbers_are_spoken_in_the_visit_language():
    assert spell_numbers("12 घर", "hi") == "बारह घर"
    assert spell_numbers("৩ দিন", "bn") == "তিন দিন"
    assert spell_numbers("Rs. 1,500", "en") == "one thousand, five hundred rupees"


def test_a_hindi_question_with_an_english_term_is_spoken_in_hindi_script():
    # the Hindi voice only knows Devanagari: "PHC" must reach it as पीएचसी, not be dropped
    assert prepare("रमेश जी के बेटे को 3 दिन से बुखार है, PHC भेजा।", "hi") == [
        "रमेश जी के बेटे को तीन दिन से बुखार है, पीएचसी भेजा."]


def test_english_read_back():
    assert prepare("You visited 12 houses in Rampur. Is everything correct?", "en") == [
        "You visited twelve houses in Rampur.", "Is everything correct?"]


def test_bengali_question_is_kept_whole():
    assert prepare("রহিম ভাই-এর মেয়ের বয়স কত?", "bn") == ["রহিম ভাই-এর মেয়ের বয়স কত?"]


@pytest.mark.parametrize("text", ["   ", "!!!", "???"])
def test_nothing_speakable_is_refused(text):
    with pytest.raises(NothingToSpeak):
        prepare(text, "hi")
