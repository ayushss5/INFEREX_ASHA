"""Synthesise the app's own sentences (sentences.json) and measure the audio, per language, for the Hindi voice review.

Sources:
  sidecar  the running TTS service (127.0.0.1:8766), i.e. exactly what the app plays (its text preparation included);
  engine   AI4Bharat Indic-TTS loaded in this process, with the working tree's tts/text.py, a chosen speaker
           (--voice female|male) and FastPitch duration scale (--pace, 1.0 = as trained).

Objective measures only; none of them is a listening verdict:
  seconds, synthesis seconds · peak and active-speech RMS level (dBFS) · clipped samples · silence before and after ·
  pauses inside the clip (>= 150 ms) · syllables per second of speech (aksharas for hi/bn, vowel groups for en) ·
  F0 median and spread (semitones between the 10th and 90th percentile; a monotone voice has a small spread) ·
  round-trip CER: the clip transcribed by the app's ASR sidecar (127.0.0.1:8765) against the text the model was given.
  CER mixes TTS clarity with ASR accuracy, so it is compared within one language, never across languages.

Clips are written to benchmark/voice_repair/audio/<label>/<lang>/<id>.wav (git- and Docker-ignored) for listening.
Run from the repo root with the TTS environment:
  tts/.venv/bin/python benchmark/voice_repair/tts/measure.py --label before --source sidecar --langs hi,bn,en
"""

import argparse
import io
import json
import re
import statistics
import time
import unicodedata
import urllib.request
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
AUDIO = HERE.parent / "audio"
RESULTS = HERE.parent / "results"
TTS_URL, ASR_URL = "http://127.0.0.1:8766", "http://127.0.0.1:8765"
ARGS = None
SILENCE_DB = -45.0      # a 20 ms frame quieter than this is silence
FRAME = 0.02


# --- audio ------------------------------------------------------------------------------------------------------

def read_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data)) as w:
        rate, frames = w.getframerate(), w.readframes(w.getnframes())
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0, rate


def to_wav(samples: np.ndarray, rate: int) -> bytes:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).round().astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate), w.writeframes(pcm.tobytes())
    return buf.getvalue()


def db(x: float) -> float:
    return float(20 * np.log10(max(x, 1e-9)))


def frames_db(samples: np.ndarray, rate: int) -> np.ndarray:
    n = int(rate * FRAME)
    count = len(samples) // n
    if not count:
        return np.array([])
    rms = np.sqrt(np.mean(samples[: count * n].reshape(count, n) ** 2, axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-9))


def syllables(text: str, lang: str) -> int:
    if lang == "en":
        return sum(max(1, len(re.findall(r"[aeiouy]+", w))) for w in re.findall(r"[a-z']+", text.lower()))
    count = 0
    chars = list(unicodedata.normalize("NFC", text))
    for i, ch in enumerate(chars):
        name = unicodedata.name(ch, "")
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        if " LETTER " in name and "VOWEL" not in name and unicodedata.name(nxt, "").endswith("SIGN VIRAMA"):
            continue                       # a consonant joined to the next one: one akshara for the cluster
        if " LETTER " in name:
            count += 1                     # a consonant with its vowel, or an independent vowel
    return count


def measure(samples: np.ndarray, rate: int, text: str, lang: str) -> dict:
    levels = frames_db(samples, rate)
    voiced = levels > SILENCE_DB
    idx = np.flatnonzero(voiced)
    lead = float(idx[0] * FRAME) if len(idx) else float(len(levels) * FRAME)
    trail = float((len(levels) - 1 - idx[-1]) * FRAME) if len(idx) else 0.0
    pauses, run = [], 0
    for v in voiced[idx[0]: idx[-1] + 1] if len(idx) else []:
        if not v:
            run += 1
        else:
            if run * FRAME >= 0.15:
                pauses.append(run * FRAME)
            run = 0
    speech = float(voiced.sum() * FRAME)
    mask = np.zeros(len(samples), dtype=bool)
    mask[: len(voiced) * int(rate * FRAME)] = np.repeat(voiced, int(rate * FRAME))
    active = samples[mask] if len(idx) else samples
    out = {
        "seconds": round(len(samples) / rate, 2),
        "peak_dbfs": round(db(float(np.max(np.abs(samples)))), 1),
        "active_rms_dbfs": round(db(float(np.sqrt(np.mean(active ** 2)))), 1),
        "clipped_samples": int(np.sum(np.abs(samples) >= 32767 / 32768)),
        "lead_silence_s": round(lead, 2), "trail_silence_s": round(trail, 2),
        "pauses": len(pauses), "pause_s": round(sum(pauses), 2),
        "syllables_per_s": round(syllables(text, lang) / speech, 2) if speech else None,
    }
    try:
        import librosa
        f0 = librosa.yin(samples, fmin=70, fmax=450, sr=rate, frame_length=1024)
        f0 = f0[(f0 > 70) & (f0 < 450)]
        level = librosa.feature.rms(y=samples, frame_length=1024, hop_length=256)[0]
        keep = f0[: len(level)][(level[: len(f0)] > 10 ** (SILENCE_DB / 20))] if len(f0) else f0
        if len(keep) > 10:
            semis = 12 * np.log2(keep / np.median(keep))
            out["f0_median_hz"] = round(float(np.median(keep)), 1)
            out["f0_spread_semitones"] = round(float(np.percentile(semis, 90) - np.percentile(semis, 10)), 2)
    except Exception as exc:   # pitch is a secondary measure
        out["f0_error"] = type(exc).__name__
    return out


# --- recognition round trip -------------------------------------------------------------------------------------

def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text.casefold())
    text = text.replace("़", "").replace("়", "").replace("ँ", "ं")   # nukta, chandrabindu
    return "".join(ch for ch in unicodedata.normalize("NFC", text) if unicodedata.category(ch)[0] in "LMN")


def cer(reference: str, hypothesis: str) -> float:
    r, h = _plain(reference), _plain(hypothesis)
    if not r:
        return 0.0
    prev = list(range(len(h) + 1))
    for i, a in enumerate(r, 1):
        cur = [i]
        for j, b in enumerate(h, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a != b)))
        prev = cur
    return round(prev[-1] / len(r), 3)


def transcribe(wav: bytes, lang: str) -> str:
    boundary = "----boloboundary"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"lang\"\r\n\r\n{lang}\r\n--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"audio\"; filename=\"clip.wav\"\r\nContent-Type: audio/wav\r\n\r\n"
            ).encode() + wav + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{ASR_URL}/transcribe", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["text"]


# --- synthesis --------------------------------------------------------------------------------------------------

def sidecar(text: str, lang: str) -> tuple[bytes, float]:
    req = urllib.request.Request(f"{ARGS.tts_url}/synthesize", data=json.dumps({"text": text, "lang": lang}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read(), float(r.headers["X-Synthesis-Seconds"])


class InProcess:
    def __init__(self, langs, voice: str, pace: float):
        import sys
        sys.path.insert(0, str(HERE.parents[2]))
        from tts.model import load_engine
        self.engine = load_engine(tuple(langs), voice=voice)
        for v in self.engine.voices.values():
            v.synthesizer.tts_model.length_scale = pace   # FastPitch duration scale: > 1 is slower
        from tts.audio import join_sentences
        from tts.text import prepare
        self.prepare, self.join = prepare, join_sentences

    def __call__(self, text: str, lang: str) -> tuple[bytes, float]:
        started = time.monotonic()
        sentences = self.prepare(text, lang, self.engine.vocabulary(lang))
        samples = self.join([self.engine.synthesize(s, lang) for s in sentences], self.engine.sample_rate)
        return to_wav(samples, self.engine.sample_rate), time.monotonic() - started


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--source", choices=("sidecar", "engine"), default="sidecar")
    ap.add_argument("--langs", default="hi,bn,en")
    ap.add_argument("--voice", default="female")
    ap.add_argument("--pace", type=float, default=1.0)
    ap.add_argument("--asr", default="hi,bn", help="languages to transcribe back ('' for none; en takes ~6 s a clip)")
    ap.add_argument("--only", default="", help="comma-separated sentence ids")
    ap.add_argument("--tts-url", default=TTS_URL)
    args = ap.parse_args()
    global ARGS
    ARGS = args
    langs = args.langs.split(",")
    synth = sidecar if args.source == "sidecar" else InProcess(langs, args.voice, args.pace)
    data = json.loads((HERE / "sentences.json").read_text(encoding="utf-8"))
    only = set(filter(None, args.only.split(",")))
    rows = []
    prepare = None
    try:
        import sys
        sys.path.insert(0, str(HERE.parents[2]))
        from tts.text import prepare
    except Exception:
        pass
    for lang in langs:
        out_dir = AUDIO / args.label / lang
        out_dir.mkdir(parents=True, exist_ok=True)
        for row in data[lang]:
            if only and row["id"] not in only:
                continue
            wav, synth_s = synth(row["text"], lang)
            (out_dir / f"{row['id']}.wav").write_bytes(wav)
            samples, rate = read_wav(wav)
            said = " ".join(prepare(row["text"], lang)) if prepare else row["text"]   # what the model was asked to say
            m = {"lang": lang, "id": row["id"], "synthesis_s": round(synth_s, 2), **measure(samples, rate, said, lang)}
            if lang in args.asr.split(","):
                heard = transcribe(wav, lang)
                m.update(asr=heard, cer=cer(said, heard))
            rows.append(m)
            print(json.dumps(m, ensure_ascii=False))
    summary = {}
    for lang in langs:
        sel = [r for r in rows if r["lang"] == lang]
        keys = ("syllables_per_s", "active_rms_dbfs", "peak_dbfs", "pause_s", "f0_median_hz", "f0_spread_semitones",
                "cer", "synthesis_s", "seconds")
        summary[lang] = {k: round(statistics.median([r[k] for r in sel if r.get(k) is not None]), 2)
                         for k in keys if any(r.get(k) is not None for r in sel)}
        summary[lang]["clipped_samples_total"] = sum(r["clipped_samples"] for r in sel)
        summary[lang]["clips"] = len(sel)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"tts_{args.label}.json").write_text(json.dumps({"args": vars(args), "summary": summary, "clips": rows},
                                                               ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\nSUMMARY (medians)")
    for lang, s in summary.items():
        print(lang, json.dumps(s, ensure_ascii=False))


if __name__ == "__main__":
    main()
