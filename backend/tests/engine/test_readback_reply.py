"""The reply to "Is everything correct?" is read as a whole utterance in the context of the read-back (engine/confirm.py).

Only words from the pack's confirmation vocabulary are decided here. A reply that gives a value (a number, a name) is
not a yes or a no to the whole record: it returns None and goes to the correction handlers, then Gemma.
"""

import pytest

from app.engine.confirm import readback_reply
from app.lang.packs import load_pack

en, hi, bn = load_pack("en"), load_pack("hi"), load_pack("bn")
PACKS = {"en": en, "hi": hi, "bn": bn}

CONFIRM = {
    "en": ["Yes.", "Yes, it is correct.", "Yes, everything is correct.", "Yes, that's right.", "Yes, all correct.",
           "Everything is correct.", "That's correct.", "All the information is correct.", "Yes, you got it right.",
           "Yes, please save it.",
           # natural variations, not in the task's list
           "Yeah, it's all correct.", "Correct, please save.", "All good.", "Yes yes, everything is fine.",
           "Yes, the details are right, thank you.", "yes it is correct"],
    "hi": ["हाँ।", "हाँ, सही है।", "हाँ, सब सही है।", "बिल्कुल सही है।", "जी हाँ, सही है।", "हाँ, सारी जानकारी सही है।",
           "हाँ, इसे सेव कर दीजिए।", "हाँ, everything correct है।", "Yes, सब सही है।",
           "जी, सब ठीक है।", "हाँ जी, बिल्कुल सही।", "सब सही लिखा है।", "हां सब सही है", "हाँ, सेव कर दो।"],
    "bn": ["হ্যাঁ।", "হ্যাঁ, ঠিক আছে।", "হ্যাঁ, সব ঠিক আছে।", "একদম ঠিক আছে।", "হ্যাঁ, সব তথ্য ঠিক আছে।",
           "হ্যাঁ, সেভ করে দিন।", "হ্যাঁ, সব correct আছে।", "Yes, সব ঠিক আছে।",
           "হ্যাঁ সব ঠিক আছে",                      # the manual test's transcript, as speech recognition gave it
           "সব ঠিক আছে।", "হ্যাঁ, একদম সঠিক।", "হ্যাঁ, সব ঠিকঠাক।"],
}
DENY = {
    "en": ["No, it is incorrect.", "No, that's not right.", "Something is wrong.", "No, not everything is correct.",
           "There is a mistake.", "Not correct.", "That is wrong.", "It isn't correct.", "Some details are wrong.",
           "Yes, but the age is wrong.", "Yes, except the number of houses.",
           "No, actually everything except the name is correct.", "The name is wrong.", "Don't save it."],
    "hi": ["नहीं, सही नहीं है।", "नहीं, कुछ गलत है।", "सारी जानकारी सही नहीं है।", "इसमें गलती है।", "गलत है।",
           "यह सही नहीं है।", "हाँ, लेकिन उम्र गलत है।", "हाँ, पर नाम गलत है।", "नाम छोड़कर सब सही है।", "सेव मत करो।"],
    "bn": ["না, ঠিক নেই।", "কিছু ভুল আছে।", "না, সব ঠিক নেই।", "এখানে ভুল আছে।", "হ্যাঁ, কিন্তু নামটা ভুল।",
           "ভুল আছে।", "না, এটা ঠিক না।", "নাম ছাড়া সব ঠিক আছে।", "হ্যাঁ, কিন্তু বয়সটা ভুল।"],
}
# never a save: unsure, a question, contradictory, or a confirmation of one field only
UNCLEAR = {
    "en": ["Maybe everything is correct.", "I think so.", "I am not sure.", "Did I say yes?", "Correct?",
           "Probably correct.", "Yes, I think it is correct.", "No, it is correct.", "Yes, no.", "Yes, the age is correct.",
           "It seems correct.", "I guess so."],
    "hi": ["शायद सब सही है।", "मुझे लगता है सही है।", "सही है क्या?", "सही है ना", "नहीं, सही है।", "पक्का नहीं।",
           "हाँ, सब ठीक लगता है।"],
    "bn": ["মনে হয় ঠিক আছে।", "ঠিক আছে কি?", "সব ঠিক আছে না", "না, ঠিক আছে।", "হয়তো ঠিক আছে।"],
}
# a value is given: not decided here (None), so the correction handlers and Gemma read it
CONTENT = {
    "en": ["Yes, but the age is 31.", "No, nine houses.", "Sorry, I meant Rohit.", "No, it has been two months.",
           "Yes, but Rahul has a cough."],
    "hi": ["हाँ, लेकिन उम्र आठ साल है।", "नहीं, घर नौ थे।", "नहीं, दो महीने से।"],
    "bn": ["না, নয়টা বাড়ি।", "হ্যাঁ, কিন্তু বয়স আট বছর।", "না, দুই মাস ধরে।"],
}


def _cases(table, expected):
    return [(lang, text, expected) for lang, texts in table.items() for text in texts]


@pytest.mark.parametrize("lang, text, expected", _cases(CONFIRM, "confirm") + _cases(DENY, "deny") + _cases(UNCLEAR, "unclear"))
def test_the_reply_is_read_as_a_whole_in_the_context_of_the_read_back(lang, text, expected):
    assert readback_reply(text, PACKS[lang]) == expected


@pytest.mark.parametrize("lang, text", [(lang, text) for lang, texts in CONTENT.items() for text in texts])
def test_a_reply_that_gives_a_value_is_left_to_the_correction_handlers(lang, text):
    assert readback_reply(text, PACKS[lang]) is None


@pytest.mark.parametrize("text", ["Yes, but", "Yes, but the age", "yes but"])
def test_yes_followed_by_but_is_never_a_confirmation(text):
    assert readback_reply(text, en) == "deny"


def test_a_plain_no_is_a_denial_and_an_empty_reply_is_unclear():
    assert readback_reply("No.", en) == "deny" and readback_reply("नहीं।", hi) == "deny" and readback_reply("না।", bn) == "deny"
    assert readback_reply("…", en) == "unclear" and readback_reply("um", en) == "unclear"


# After "What should I change?": she says nothing needs changing. The record is then read back again for a fresh yes.
from app.engine.confirm import nothing_to_change  # noqa: E402


@pytest.mark.parametrize("lang, text", [
    ("en", "No."), ("en", "Nothing."), ("en", "No, nothing."),
    ("en", "Yes, everything is correct."), ("en", "No, it's all fine."), ("en", "Yes."),
    ("hi", "कुछ नहीं।"), ("hi", "नहीं, कुछ नहीं।"), ("hi", "सब सही है।"), ("hi", "नहीं।"),
    ("bn", "না, কিছু না।"), ("bn", "কিছু বদলাতে হবে না।"), ("bn", "সব ঠিক আছে।"),
])
def test_nothing_to_change_is_recognised_after_what_should_i_change(lang, text):
    assert nothing_to_change(text, PACKS[lang]) is True


@pytest.mark.parametrize("lang, text", [
    ("en", "No, the age is 31."), ("en", "The age."), ("en", "There is a mistake."), ("en", "Nothing is correct."),
    ("en", "Nothing, everything is correct."),   # "nothing" + more words could be "Nothing is correct": asked again
    ("en", "Nothing?"), ("hi", "नहीं, उम्र 31 साल है।"), ("bn", "না, নয়টা বাড়ি।"), ("en", "Maybe nothing."),
])
def test_a_correction_or_a_doubt_is_not_nothing_to_change(lang, text):
    assert nothing_to_change(text, PACKS[lang]) is False
