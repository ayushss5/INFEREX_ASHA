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
    "ask.village", "ask.households_visited", "ask.illness_reported", "ask.vaccine", "ask.count", "ask.person_name",
    "ask.symptoms", "ask.referred_to", "ask.age_years", "ask.duration_days", "ask.relation", "who.household",
    "identity.spelling", "identity.recovery", "referral.none",
    "readback.header", "readback.households", "readback.vaccine_due", "readback.vaccine_given",
    "readback.sick_referral", "readback.home_visit", "readback.question",
    "readback.households_only", "readback.village_only", "readback.sick_symptoms", "readback.sick_referred",
    "readback.illness_no", "readback.illness_unknown",
    "readback.partial_entry", "readback.unconfirmed", "readback.no_details", "readback.no_referral",
    "ask.person_name.pregnancy", "ask.person_name.newborn", "ask.person_name.child", "ask.pregnancy_month",
    "ask.anc_checkups", "ask.baby_age_days", "ask.delivery_place", "ask.breastfeeding", "ask.child_age_months",
    "ask.immunization_up_to_date", "readback.pregnancy_month", "readback.anc_checkups", "readback.baby_age_days",
    "readback.delivery_place.home", "readback.delivery_place.facility", "readback.breastfeeding.yes",
    "readback.breastfeeding.no", "readback.child_age_months", "readback.immunization_up_to_date.yes",
    "readback.immunization_up_to_date.no",
    "ask.referred", "who.patient", "who.patient_speaker", "who.patient_relation", "readback.referred_place_unknown",
    "rel.brother", "rel.sister",
    "duration.span", "duration.today", "duration.and", "duration.half.0", "duration.half.1", "duration.half.2",
    "duration.half.n", "duration.unit.hour", "duration.unit.day", "duration.unit.week", "duration.unit.month",
    "duration.unit.year", "hint.duration_days",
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
    "choice.delivery_place.home", "choice.delivery_place.facility", "field.patient_name", "field.referred",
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
    # Who the patient is (engine/identity.py). Templates use {name}, {relation}, {old} and {new} slots.
    bare_relations: dict[str, str] = {}     # relation words recognised only as a whole reply ("भाई" is also an honorific)
    own_possessives: list[str] = []         # "my": "my mother Sita" is the speaker's mother
    other_possessives: list[str] = []       # "his", "उनका", "ওঁর": a relative of the person asked about
    honorifics: list[str] = []              # allowed inside a name ("Ramesh ji", "রহিম দা")
    not_names: list[str] = []               # words that are never a name on their own (pronouns, "patient", symptoms)
    name_replies: list[str] = []            # answers to "what is the name?" that give only a name
    relation_replies: list[str] = []        # answers that give a relation and a name ("{relation} {name}")
    name_corrections: list[str] = []        # "not {old}, {new}", "the name is {new}"
    loose_name_corrections: list[str] = []  # "sorry, I meant {new}": accepted only for a capitalised name
    household_words: list[str] = []         # "house", "घर", "বাড়ি": a named household is not a named patient
    someone_words: list[str] = []           # "someone", "किसी", "কারও"
    illness_states: list[str] = []          # "{name} is unwell", "{name} बीमार है", "{name} অসুস্থ"
    symptom_markers: list[str] = []         # between a name and her symptom: "has", "को"; "" = nothing needed (bn)
    symptom_window: int = 0                 # how many words may stand between the marker and the symptom (0: any)
    symptom_qualifiers: list[str] = []      # the only other words allowed there: "a", "high", "तेज़", "খুব"
    # How long someone has been unwell (engine/answers.py)
    duration_units: dict[str, int] = {}     # "days": 1, "weeks": 7
    duration_phrases: dict[str, int] = {}   # "since yesterday": 1, "a week": 7
    duration_words: list[str] = []          # words that may surround a duration answer ("for", "since", "से", "ধরে")
    duration_other_units: list[str] = []    # months, years, hours: not a number of days (a lone number before them)
    time_units: dict[str, str] = {}         # every unit word: "hours": "hour", "महीने": "month", "মান্থস": "month"
    duration_today: list[str] = []          # "since this morning", "आज सुबह से", "আজ সকাল থেকে": under a day
    duration_fractions: dict[str, float] = {}   # a quantity said as a word before a unit: "डेढ़": 1.5, "half a": 0.5
    duration_half_before: list[str] = []    # "साढ़े तीन", "সাড়ে তিন": three and a half
    duration_half_after: list[str] = []     # "one and a half months", "a year and a half"
    duration_one: list[str] = []            # "a month", "an hour": one, only right before a unit
    duration_joiners: list[str] = []        # "two months and three days", "दो महीने और तीन दिन"
    duration_markers: list[str] = []        # "for", "since", "से", "ধরে": a number of years is a duration, not an age
    age_markers: dict[str, list[str]] = {}  # "before"/"after" a number of years or months that makes it an age:
                                            # "20 years old", "उम्र 20 साल", "20 साल का", "বয়স 20 বছর"
    # The reply to "Is everything correct?" (engine/confirm.py), read as a whole: every word must be one of these
    confirm_words: list[str] = []           # "correct", "सही", "ঠিক": the record is right
    mistake_words: list[str] = []           # "wrong", "गलती", "ভুল", "सही नहीं": something in it is not
    negation_words: list[str] = []          # "isn't", "don't", "मत", "নেই" (with engine/identity.NEGATIONS)
    contrast_words: list[str] = []          # "but", "except", "लेकिन", "छोड़कर", "কিন্তু", "ছাড়া": an exception
    save_words: list[str] = []              # "please save it", "सेव कर दीजिए", "সেভ করে দিন"
    confirm_unsure: list[str] = []          # "seems", "लगता है", "মনে হচ্ছে" (with hedges and dont_know)
    confirm_frame: list[str] = []           # words around them that add nothing: "it is", "everything", "सारी जानकारी"
    record_words: list[str] = []            # a part of the record ("name", "नाम", "বয়স"), with field_keywords
    no_change: list[str] = []               # after "What should I change?": "nothing", "कुछ नहीं", "কিছু না"
    # Whether she referred the patient (engine/answers.py)
    referral_no: list[str] = []             # "did not refer", "रेफ़र नहीं किया", "রেফার করিনি"
    referral_yes: list[str] = []            # "referred", "भेजा", "পাঠিয়েছি" (past tense only: "will refer" is not yes)
    facility_words: list[str] = []          # "hospital", "अस्पताल", "হাসপাতাল": a facility, even one not in the list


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
