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

# Output level per language, in dB. The Hindi checkpoint's voice comes out about 6.5 dB louder than the Bengali one
# (median active level -18.9 against -25.4 dBFS on the app's own prompts, peaks near -3 dBFS; benchmark/voice_repair/
# results/tts_before.json), so a language switch jumped in loudness. Turning Hindi down cannot clip.
OUTPUT_GAIN_DB = {"hi": -6.0}


def parse_voices(value: str | None) -> dict[str, str]:
    """TTS_VOICES ("hi=male") -> {"hi": "male"}: a speaker for one language, the others keep TTS_VOICE."""
    voices = {}
    for part in filter(None, (p.strip() for p in (value or "").split(","))):
        lang, sep, voice = part.partition("=")
        lang, voice = lang.strip(), voice.strip()
        if not sep or lang not in SUPPORTED or voice not in VOICES:
            raise ValueError(f"TTS_VOICES must look like hi=male (languages {', '.join(SUPPORTED)}; voices "
                             f"{', '.join(VOICES)})")
        voices[lang] = voice
    return voices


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
