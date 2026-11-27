import pytest

from app.lang.yesno import classify_short

CASES = [
    ("हाँ", "yes"), ("हां जी", "yes"), ("जी हाँ, सही है", "yes"), ("हाँ, सही है।", "yes"), ("ठीक है", "yes"),
    ("नहीं", "no"), ("जी नहीं", "no"), ("ना", "no"),
    ("पता नहीं", "dont_know"), ("पता नहीं।", "dont_know"),
    ("हाँ, लेकिन उम्र आठ साल है", "other"), ("नहीं, घर तेरह थे", "other"),
    ("हम्म…", "unclear"), ("", "unclear"), ("हाँ नहीं", "unclear"), ("ठीक है ना?", "unclear"), ("सही है?", "unclear"),
    ("घर", "unclear"),
]


@pytest.mark.parametrize("text,expected", CASES)
def test_classify_short_hindi(hi, text, expected):
    assert classify_short(text, hi) == expected
