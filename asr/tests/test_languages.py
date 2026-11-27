import pytest

from asr.languages import APP_TO_MODEL, MODEL_LANGUAGES, SUPPORTED, UnsupportedLanguage, to_model_code


@pytest.mark.parametrize("app_code, model_code", [("hi", "hi"), ("bn", "bn"), ("ta", "ta")])
def test_app_languages_map_to_model_codes(app_code, model_code):
    assert to_model_code(app_code) == model_code


def test_supported_is_hindi_bengali_tamil_in_order():
    assert SUPPORTED == ("hi", "bn", "ta")


@pytest.mark.parametrize("code", ["en", "", "HI", "xx", "hi-IN"])
def test_unsupported_codes_raise(code):
    with pytest.raises(UnsupportedLanguage) as info:
        to_model_code(code)
    assert info.value.lang == code


def test_english_is_not_a_model_language():
    assert "en" not in MODEL_LANGUAGES


def test_every_mapped_code_is_one_the_model_has():
    assert set(APP_TO_MODEL.values()) <= MODEL_LANGUAGES
    assert len(MODEL_LANGUAGES) == 22
