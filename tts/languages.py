"""Which Bolo ASHA languages the sidecar speaks, and the AI4Bharat Indic-TTS checkpoint for each.

Indic-TTS ships one monolingual FastPitch + HiFi-GAN pair per language, each trained jointly on a male and a
female speaker (inference/README.md in github.com/AI4Bharat/Indic-TTS). "en" is the Indian-English checkpoint
(run name "indianenglish_fastpitch_indictts_all_" in its config.json), not a US/UK voice.
"""

# Bolo ASHA language code -> Indic-TTS release asset (<code>.zip). Same codes today; kept explicit on purpose.
APP_TO_CHECKPOINT = {"hi": "hi", "bn": "bn", "en": "en"}
SUPPORTED = tuple(APP_TO_CHECKPOINT)

# Speaker names stored in each checkpoint's fastpitch/speakers.pth. The model cards give no "recommended" voice
# (unlike Parler-TTS), so one voice is used everywhere: female, like the ASHA workers the app speaks to.
VOICES = ("female", "male")
DEFAULT_VOICE = "female"


class UnsupportedLanguage(ValueError):
    def __init__(self, lang: str, supported: tuple[str, ...] = SUPPORTED):
        super().__init__(f"language {lang!r} is not supported for speech synthesis; supported: {', '.join(supported)}")
        self.lang = lang


def parse_languages(value: str | None) -> tuple[str, ...]:
    """TTS_LANGUAGES ("hi,bn") -> ("hi", "bn"), in SUPPORTED order. Unset or empty means all of them."""
    if not value or not value.strip():
        return SUPPORTED
    wanted = {part.strip() for part in value.split(",") if part.strip()}
    unknown = wanted - set(SUPPORTED)
    if unknown:
        raise ValueError(f"TTS_LANGUAGES has unsupported codes {sorted(unknown)}; choose from {', '.join(SUPPORTED)}")
    return tuple(code for code in SUPPORTED if code in wanted)


def check_language(lang: str, enabled: tuple[str, ...] = SUPPORTED) -> str:
    if lang not in enabled:
        raise UnsupportedLanguage(lang, enabled)
    return APP_TO_CHECKPOINT[lang]
