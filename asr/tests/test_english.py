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


def test_a_container_may_download_the_english_model_once_when_allowed(monkeypatch):
    import sys
    import types

    from asr import english
    seen = {}

    class Whisper:
        def __init__(self, model, **kw):
            seen.update(kw)
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Whisper))
    monkeypatch.delenv("ASR_ENGLISH_DOWNLOAD", raising=False)   # the asr/Dockerfile image sets it
    english.load_english()
    assert seen["local_files_only"] is True                 # default: only a model already on this machine
    monkeypatch.setenv("ASR_ENGLISH_DOWNLOAD", "1")
    english.load_english()
    assert seen["local_files_only"] is False and seen["revision"] == english.REVISION   # pinned revision, fetched once


class ByHotwords(WhisperStub):
    """Returns one transcript when hotwords are given and another without them, recording each call's hotwords."""
    def __init__(self, with_hotwords, without):
        self.with_hotwords, self.without, self.calls = with_hotwords, without, []

    def transcribe(self, samples, **options):
        self.calls.append(options.get("hotwords"))
        text, logprob = self.with_hotwords if options.get("hotwords") else self.without
        return iter([SimpleNamespace(text=text, avg_logprob=logprob)]), None


def test_the_vocabulary_read_back_as_speech_is_decoded_again_without_it():
    # measured on a 1 s "Rahul.": the hotwords came back as the transcript, with a confident -0.18
    echo = ("ANM, PHC, ORS, IFA, ANM, PHC, ORS, IFA, ANM, PHC,", -0.18)
    model = ByHotwords(echo, (" Rahul.", -0.3))
    assert EnglishEngine(model).transcribe(np.zeros(16000), "en", "") == "Rahul."
    assert model.calls[0] and model.calls[1] is None


def test_an_echo_is_never_returned_even_when_the_second_decode_is_unsure():
    model = ByHotwords(("ANM, PHC, ORS, IFA.", -0.18), (" Not good.", -1.2))
    assert EnglishEngine(model).transcribe(np.zeros(16000), "en", "") == ""   # she is asked to record again


def test_a_short_answer_of_field_words_is_kept():
    model = ByHotwords(("PHC.", -0.2), ("Pee, etch, see.", -0.4))
    assert EnglishEngine(model).transcribe(np.zeros(16000), "en", "") == "PHC."
    assert model.calls == [model.calls[0]]   # decoded once
