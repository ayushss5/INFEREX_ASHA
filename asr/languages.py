"""Which Bolo ASHA languages the sidecar transcribes, and the model language code for each.

MODEL_LANGUAGES is the list hard-coded in the model's remote code (model_onnx.py: one joint_post_net_<code>.onnx
head per language) and on the model card. English is not one of them, so English stays typed / scripted.
"""

MODEL_LANGUAGES = frozenset({
    "as", "bn", "brx", "doi", "gu", "hi", "kn", "kok", "ks", "mai", "ml",
    "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd", "ta", "te", "ur",
})

# Bolo ASHA language code -> IndicConformer language code (same ISO codes today; kept explicit on purpose).
APP_TO_MODEL = {"hi": "hi", "bn": "bn", "ta": "ta"}
SUPPORTED = tuple(APP_TO_MODEL)


class UnsupportedLanguage(ValueError):
    def __init__(self, lang: str):
        super().__init__(f"language {lang!r} is not supported for speech recognition; supported: {', '.join(SUPPORTED)}")
        self.lang = lang


def to_model_code(lang: str) -> str:
    try:
        return APP_TO_MODEL[lang]
    except KeyError:
        raise UnsupportedLanguage(lang) from None
