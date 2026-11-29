"""Hindi voice variants, measured the same way as measure.py, in one process (the running TTS service is not touched).

Only settings the installed AI4Bharat Indic-TTS checkpoint already supports are tried; nothing is trained or downloaded:
  speaker   female (the app's default) or male: both are in the Hindi checkpoint's speakers.pth;
  pace      FastPitch duration scale (1.0 as trained; 1.1 is about 10 % slower);
  acronyms  "joined" (पीएचसी, as tts/text.py writes them) or "spaced" (पी एच सी): letter names said one by one.

Writes clips to benchmark/voice_repair/audio/exp/<variant>/hi/ and results/tts_experiment.json.
Run from the repo root:  tts/.venv/bin/python benchmark/voice_repair/tts/experiment.py
"""

import json
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[2]))
sys.path.insert(0, str(HERE))

import measure  # noqa: E402
from tts import text as tts_text  # noqa: E402
from tts.audio import join_sentences  # noqa: E402
from tts.model import load_engine  # noqa: E402

VARIANTS = [   # (name, speaker, pace, acronyms)
    ("female_1.0_joined", "female", 1.0, "joined"),
    ("female_1.0_spaced", "female", 1.0, "spaced"),
    ("female_1.1_spaced", "female", 1.1, "spaced"),
    ("male_1.0_spaced", "male", 1.0, "spaced"),
    ("male_1.1_spaced", "male", 1.1, "spaced"),
]
original_latin_word = tts_text._latin_word


def spaced_latin_word(match, lang):
    word = match.group(0)
    bare = word.split("'")[0]
    if lang != "en" and bare.isupper() and len(bare) <= 6 and bare.upper() not in tts_text.WORDS:
        return " ".join(tts_text.LETTERS[lang][c] for c in bare)
    return original_latin_word(match, lang)


def main():
    data = json.loads((HERE / "sentences.json").read_text(encoding="utf-8"))["hi"]
    engine = load_engine(("hi",), voice="female")
    voice = engine.voices["hi"]
    synthesizer = voice.synthesizer
    results = {}
    for name, speaker, pace, acronyms in VARIANTS:
        tts_text._latin_word = spaced_latin_word if acronyms == "spaced" else original_latin_word
        synthesizer.tts_model.length_scale = pace
        voice.speaker = speaker
        out_dir = measure.AUDIO / "exp" / name / "hi"
        out_dir.mkdir(parents=True, exist_ok=True)
        rows = []
        for row in data:
            started = time.monotonic()
            sentences = tts_text.prepare(row["text"], "hi", engine.vocabulary("hi"))
            samples = join_sentences([engine.synthesize(s, "hi") for s in sentences], engine.sample_rate)
            elapsed = time.monotonic() - started
            wav = measure.to_wav(samples, engine.sample_rate)
            (out_dir / f"{row['id']}.wav").write_bytes(wav)
            said = " ".join(sentences)
            m = {"id": row["id"], "synthesis_s": round(elapsed, 2), **measure.measure(samples, engine.sample_rate, said, "hi")}
            heard = measure.transcribe(wav, "hi")
            m.update(said=said, asr=heard, cer=measure.cer(said, heard))
            rows.append(m)
        keys = ("syllables_per_s", "active_rms_dbfs", "peak_dbfs", "f0_median_hz", "f0_spread_semitones", "synthesis_s",
                "seconds")
        summary = {k: round(statistics.median([r[k] for r in rows if r.get(k) is not None]), 2) for k in keys}
        summary["cer_mean"] = round(statistics.mean(r["cer"] for r in rows), 3)
        summary["clips_with_errors"] = sum(r["cer"] > 0 for r in rows)
        summary["pause_s_total"] = round(sum(r["pause_s"] for r in rows), 2)
        results[name] = {"summary": summary, "clips": rows}
        print(name, json.dumps(summary, ensure_ascii=False))
        for r in rows:
            if r["cer"] > 0:
                print(f"    {r['id']}: {r['said']}  ->  {r['asr']}  (cer {r['cer']})")
    tts_text._latin_word = original_latin_word
    (measure.RESULTS / "tts_experiment.json").write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n",
                                                         encoding="utf-8")


if __name__ == "__main__":
    main()
