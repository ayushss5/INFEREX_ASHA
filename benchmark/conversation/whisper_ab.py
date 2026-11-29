"""Same Whisper model and settings as asr/english.py, each saved TTS reply transcribed with and without hotwords."""
import sys
from pathlib import Path
from faster_whisper import WhisperModel
from asr.audio import prepare
from asr.english import FIELD_VOCABULARY, MODEL, REVISION
import numpy as np

model = WhisperModel(MODEL, revision=REVISION, local_files_only=True, device="cpu", compute_type="int8", cpu_threads=4)
for wav in sorted(Path(sys.argv[1]).glob("en_*.wav")):
    samples, seconds = prepare(wav.read_bytes())   # exactly as asr/server.py prepares an upload
    row = [wav.with_suffix(".txt").read_text(), f"{seconds:.1f}s"]
    for hot in (FIELD_VOCABULARY, None):
        segs, _ = model.transcribe(samples, language="en", beam_size=5, temperature=0.0, condition_on_previous_text=False, hotwords=hot)
        segs = list(segs)
        row.append(("hot: " if hot else "none: ") + "".join(s.text for s in segs).strip() + f" [{min((s.avg_logprob for s in segs), default=0):.2f}]")
    print(" | ".join(row), flush=True)
