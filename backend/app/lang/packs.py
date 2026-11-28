"""Language packs: everything language-specific lives in languages/<code>/ and demo/scenarios/<code>.json.

The engine never hardcodes a language. Adding a language means adding a pack and passing its tests.
"""

import json
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.config import Settings

PROMPT_KEYS = [
    "welcome", "press_to_speak",
    "ask.village", "ask.households_visited", "ask.vaccine", "ask.count", "ask.person_name",
    "ask.symptoms", "ask.referred_to", "ask.age_years", "ask.duration_days", "ask.relation", "who.household",
    "identity.spelling", "identity.recovery", "referral.none",
    "readback.header", "readback.households", "readback.vaccine_due", "readback.vaccine_given",
    "readback.sick_referral", "readback.home_visit", "readback.question",
    "readback.households_only", "readback.village_only", "readback.sick_symptoms", "readback.sick_referred",
    "readback.partial_entry", "readback.unconfirmed", "readback.no_details", "readback.no_referral",
    "ask.person_name.pregnancy", "ask.person_name.newborn", "ask.person_name.child", "ask.pregnancy_month",
    "ask.anc_checkups", "ask.baby_age_days", "ask.delivery_place", "ask.breastfeeding", "ask.child_age_months",
    "ask.immunization_up_to_date", "readback.pregnancy_month", "readback.anc_checkups", "readback.baby_age_days",
    "readback.delivery_place.home", "readback.delivery_place.facility", "readback.breastfeeding.yes",
    "readback.breastfeeding.no", "readback.child_age_months", "readback.immunization_up_to_date.yes",
    "readback.immunization_up_to_date.no",
    "repeat_yes_no", "repeat_unsure", "ask_correction", "too_short", "saved", "picker_hint", "network_retry",
]

UI_KEYS = [
    "app_name", "demo_banner", "live_chip", "external_audio_notice", "choose_language", "coming_later",
    "start_visit", "scripted_tag", "typed_tag", "spoken_tag", "type_instead", "send", "mic_unavailable",
    "stt_unavailable", "recording_unusable", "transcript_title",
    "status.confirmed", "status.needs_check", "status.missing", "save", "saved", "pending_sync",
    "sync_failed", "incentive_earned", "incentive_pending", "incentive_label", "incomplete_entries",
    "dont_know", "demo_data", "yes", "no", "retry",
    "field.village", "field.households_visited", "field.person_name", "field.relation", "field.age_years",
    "field.vaccine", "field.count", "field.symptoms", "field.duration_days", "field.referred_to",
    "entry.sick_referral", "entry.vaccine_due", "entry.vaccine_given", "entry.home_visit",
    "entry.pregnancy", "entry.newborn", "entry.child", "field.pregnancy_month", "field.anc_checkups", "field.baby_age_days",
    "field.delivery_place", "field.breastfeeding", "field.child_age_months", "field.immunization_up_to_date",
    "choice.delivery_place.home", "choice.delivery_place.facility",
    "corrected_mark", "another_visit", "choose_clip", "listening", "processing", "change_language",
    "today_register", "your_reply", "patient_picker_name", "ok", "worker_name", "visit_saved_title", "speak", "stop", "delete", "fell_back", "storage_fallback",
    "leave_demo", "setup_title", "setup_name", "setup_village", "setup_continue", "setup_failed", "mic_denied", "mic_policy", "mic_insecure", "mic_unsupported", "mic_no_device", "mic_busy", "mic_failed", "mic_retry", "recording_silent", "recording_too_long", "stt_failed", "stt_no_language", "heard_title", "heard_hint", "record_again", "speak_again", "speak_stop", "speech_preparing", "speech_failed", "my_visits", "no_visits", "visit_complete", "visit_needs_check",
]


class RegistryLang(BaseModel):
    code: str
    name_native: str
    name_en: str
    script: str
    dir: Literal["ltr", "rtl"] = "ltr"
    status: Literal["demo", "planned"] = "planned"


class Lexicon(BaseModel):
    yes: list[str]
    no: list[str]
    fillers: list[str] = []
    tag_particles: list[str] = []
    correction_markers: list[str] = []
    dont_know: list[str] = []
    hedges: list[str] = []           # she is unsure of the value ("शायद", "মনে হয়"): it stays to be checked
    number_hedges: list[str] = []    # unsure only right before a number ("about 7", "करीब 7"; "करीब" also means "near")
    numeric_answer_prefixes: dict[str, list[str]] = {}
    number_words: dict[str, int] = {}
    number_suffixes: list[str] = []   # classifiers glued to numbers, e.g. bn "বারোটা" → 12
    case_suffixes: list[str] = []     # case endings glued to names, e.g. bn "ভাইয়ের"
    term_variants: dict[str, str] = {}
    field_keywords: dict[str, str] = {}
    relations: dict[str, str] = {}
    choices: dict[str, list[str]] = {}
    choice_words: dict[str, dict[str, list[str]]] = {}  # words that mean each answer of a fixed-answer field
    unit_words: dict[str, list[str]] = {}                # words that may follow a number answer ("पाँच महीने")


class EntryRule(BaseModel):
    type: str
    pattern: str
    optional: dict[str, str] = {}


class Rules(BaseModel):
    clauses_split: str = r"[।.!?;]+"
    village: list[str] = []
    households: list[str] = []
    entries: list[EntryRule] = []


class ScenarioStep(BaseModel):
    id: str
    transcript: str
    audio: str | None = None


class Scenario(BaseModel):
    steps: list[ScenarioStep] = []
    replies: dict[str, list[str]] = {}

    def step(self, clip_id: str) -> ScenarioStep | None:
        return next((s for s in self.steps if s.id == clip_id), None)


class Case(BaseModel):
    id: str
    kind: str
    transcript: str
    expected: dict


class LanguagePack(BaseModel):
    code: str
    verified: bool = False
    dir: Literal["ltr", "rtl"] = "ltr"
    stt: dict[str, str] = {}
    tts: dict[str, dict] = {}
    fonts: list[str] = []
    ui: dict[str, str]
    prompts: dict[str, str]
    lexicon: Lexicon
    rules: Rules = Field(default_factory=Rules)
    cases: list[Case] = []
    scenario: Scenario = Field(default_factory=Scenario)


def _dirs(languages_dir: str | None, demo_dir: str | None) -> tuple[Path, Path]:
    s = Settings()
    return Path(languages_dir or s.languages_dir), Path(demo_dir or s.demo_dir)


def _read(path: Path, default=None):
    if not path.exists():
        if default is None:
            raise FileNotFoundError(path)
        return default
    return json.loads(path.read_text(encoding="utf-8"))


@cache
def load_registry(languages_dir: str | None = None) -> tuple[RegistryLang, ...]:
    langs, _ = _dirs(languages_dir, None)
    return tuple(RegistryLang(**item) for item in _read(langs / "registry.json"))


@cache
def load_pack(code: str, languages_dir: str | None = None, demo_dir: str | None = None) -> LanguagePack:
    langs, demo = _dirs(languages_dir, demo_dir)
    base = langs / code
    meta = _read(base / "pack.json")
    return LanguagePack(
        **meta,
        ui=_read(base / "ui.json"),
        prompts=_read(base / "prompts.json"),
        lexicon=Lexicon(**_read(base / "lexicon.json")),
        rules=Rules(**_read(base / "rules.json", {})),
        cases=[Case(**c) for c in _read(base / "cases.json", [])],
        scenario=Scenario(**_read(demo / "scenarios" / f"{code}.json", {})),
    )


def list_demo_languages(languages_dir: str | None = None) -> list[str]:
    langs, _ = _dirs(languages_dir, None)
    return [lang.code for lang in load_registry(languages_dir) if (langs / lang.code / "pack.json").exists()]
