from app.lang.normalize import contains, normalize, parse_int


def test_number_words_to_digits(hi):
    assert normalize("दो बच्चों", hi) == "2 बच्चों"
    assert normalize("बारह घर", hi) == "12 घर"


def test_native_digits(hi):
    assert normalize("१२ घर", hi) == "12 घर"


def test_term_variants_multiword_and_case(hi):
    assert normalize("पी एच सी भेजा", hi) == "PHC भेजा"
    assert normalize("phc भेजा", hi) == "PHC भेजा"
    assert normalize("पीएचसी भेजा।", hi) == "PHC भेजा"


def test_punctuation_and_whitespace(hi):
    assert normalize("  हाँ,   सही   है।  ", hi) == "हाँ सही है"
    assert normalize("उप-केंद्र भेजा", hi) == "उप-केंद्र भेजा"


def test_parse_int(hi):
    assert parse_int("सात साल।", hi) == 7
    assert parse_int("पता नहीं", hi) is None
    assert parse_int("12", hi) == 12


def test_english_terms_inside_hindi_are_preserved(hi):
    # Review Focus 5: code-mixed English must not break or switch anything
    assert normalize("measles का टीका", hi) == "measles का टीका"
    assert normalize("Measles का टीका", hi) == "measles का टीका"


def test_contains_is_token_aware(hi):
    assert contains("रमेश जी के बेटे को", "रमेश जी", hi)
    assert contains("आज रामपुर में बारह घर गई।", "12 घर", hi)
    assert not contains("रमेश जी", "रमे", hi)
    assert not contains("बारह घर", "पंद्रह घर", hi)
