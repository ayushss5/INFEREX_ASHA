from types import SimpleNamespace

import numpy as np

from asr.english import EnglishEngine


class WhisperStub:
    def __init__(self, segments):
        self.segments = segments

    def transcribe(self, samples, **options):
        assert options["language"] == "en"
        return iter(self.segments), None


def test_english_keeps_names_numbers_and_negation_verbatim():
    model = WhisperStub([SimpleNamespace(text="Anjali is seven. No fever.", avg_logprob=-0.2)])
    assert EnglishEngine(model).transcribe(np.zeros(16000), "en", "") == "Anjali is seven. No fever."


def test_an_uncertain_segment_is_not_silently_dropped_from_the_utterance():
    model = WhisperStub([
        SimpleNamespace(text="Anjali is seven.", avg_logprob=-0.2),
        SimpleNamespace(text=" No fever.", avg_logprob=-1.1),
    ])
    assert EnglishEngine(model).transcribe(np.zeros(16000), "en", "") == ""


def test_field_vocabulary_is_given_to_the_recognizer():
    seen = {}

    class Capture(WhisperStub):
        def transcribe(self, samples, **options):
            seen.update(options)
            return super().transcribe(samples, **options)

    EnglishEngine(Capture([SimpleNamespace(text="Sent to the PHC.", avg_logprob=-0.2)])).transcribe(np.zeros(16000), "en", "")
    for term in ("ASHA", "ANM", "PHC", "CHC", "ORS"):
        assert term in seen["hotwords"]
    assert seen.get("initial_prompt") is None   # a prompt can be echoed back as speech; hotwords only bias spelling
