"""Offline English speech recognition using a cached Whisper checkpoint."""

import os

import numpy as np

MODEL = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
REVISION = "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"
PROVIDER = "faster-whisper"
MIN_AVERAGE_LOG_PROBABILITY = -1.0
# Words an ASHA worker says that Whisper otherwise spells as ordinary English ("ANM" -> "A&M", "ORS" -> "oars").
# Hotwords only bias spelling; unlike an initial prompt they are not echoed back as speech when audio is unclear.
FIELD_VOCABULARY = "ASHA, ANM, PHC, CHC, ORS, IFA, Anganwadi, measles, BCG, OPV, pentavalent, diarrhoea"


class EnglishEngine:
    def __init__(self, model):
        self.model = model

    def transcribe(self, samples: np.ndarray, lang: str, decoder: str) -> str:
        segments, _ = self.model.transcribe(
            samples, language="en", beam_size=5, temperature=0.0, condition_on_previous_text=False,
            hotwords=FIELD_VOCABULARY,
        )
        parts = []
        for segment in segments:
            if segment.avg_logprob < MIN_AVERAGE_LOG_PROBABILITY:
                # Ask for another recording rather than silently dropping an uncertain phrase.
                return ""
            parts.append(segment.text)
        return "".join(parts).strip()


def load_english() -> EnglishEngine:
    from faster_whisper import WhisperModel

    # ASR_ENGLISH_DOWNLOAD=1 (containers): fetch the pinned revision into the Hugging Face cache on first start.
    download = os.environ.get("ASR_ENGLISH_DOWNLOAD") == "1"
    model = WhisperModel(MODEL, revision=REVISION, local_files_only=not download,
                         device="cpu", compute_type="int8", cpu_threads=4)
    return EnglishEngine(model)
