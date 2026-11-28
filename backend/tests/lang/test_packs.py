import pytest

from app.lang.packs import PROMPT_KEYS, UI_KEYS, list_demo_languages, load_pack, load_registry

SCHEDULED = "as bn brx doi gu hi kn ks kok mai ml mni mr ne or pa sa sat sd ta te ur".split()


def test_registry_has_22_scheduled_plus_en():
    codes = [lang.code for lang in load_registry()]
    assert len(codes) == 23
    assert set(codes) == set(SCHEDULED) | {"en"}


def test_rtl_languages_marked():
    rtl = {lang.code for lang in load_registry() if lang.dir == "rtl"}
    assert {"ur", "ks", "sd"} <= rtl


def test_only_demo_langs_have_packs():
    assert list_demo_languages() == ["bn", "hi", "en"]


def test_planned_never_supported():
    statuses = {lang.status for lang in load_registry()}
    assert statuses <= {"demo", "planned"}


def test_pack_prompt_keys_complete():
    pack = load_pack("hi")
    assert set(PROMPT_KEYS) <= set(pack.prompts)
    assert set(UI_KEYS) <= set(pack.ui)


def test_hindi_scenario_has_seven_worker_lines():
    pack = load_pack("hi")
    ids = [step.id for step in pack.scenario.steps]
    assert ids == ["visit_main", "answer_age", "answer_dont_know", "correct_households", "yes_but", "confirm_yes", "unclear"]


@pytest.mark.parametrize("code", ["hi", "bn", "en"])
def test_every_demo_pack_has_every_prompt_and_ui_key(code):
    pack = load_pack(code)
    assert set(PROMPT_KEYS) - set(pack.prompts) == set()
    assert set(UI_KEYS) - set(pack.ui) == set()
