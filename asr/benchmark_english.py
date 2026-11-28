"""Reproduce the English ASR comparison using local, synthetic Indian-English speech.

Run as a module from the repository root. Generate WAVs with --prepare, then use
--backend http://127.0.0.1:8080 for an HTTP run or --model base.en / small.en
for a local CPU comparison. Each run prints results as JSON.
"""

import argparse
import io
import json
import re
import resource
import statistics
import subprocess
import tempfile
import sys
import time
import wave
from dataclasses import dataclass
from pathlib import Path

import httpx
import numpy as np

from .audio import prepare


@dataclass(frozen=True)
class Case:
    id: str
    reference: str
    entities: tuple[str, ...] = ()
    negations: tuple[str, ...] = ()
    rate: float = 1.0
    noise_db: int | None = None


CASES = (
    Case("households", "Today I visited twelve households in Rampur.", ("Rampur", "households")),
    Case("patient", "The patient is Anjali. She is seven years old.", ("Anjali", "years old")),
    Case("relationship", "Ravi is her husband. Her mother is Kamala.", ("Ravi", "husband", "mother", "Kamala")),
    Case("neighbour", "I spoke with Sita, her neighbour, and her child.", ("Sita", "neighbour", "child")),
    Case("duration", "She has had diarrhoea for three days and cough for two weeks.",
         ("diarrhoea", "cough", "three days", "two weeks")),
    Case("frequency", "The child has a cough twice a day.", ("child", "cough", "twice a day")),
    Case("no-fever", "No fever.", ("fever",), ("no fever",)),
    Case("mixed-negation", "He has a cough, but no fever and no vomiting.",
         ("cough", "fever", "vomiting"), ("no fever", "no vomiting")),
    Case("contrast", "She does not have a headache. Her mother has a fever.",
         ("headache", "mother", "fever"), ("not have a headache",)),
    Case("count-correction", "I visited fifteen houses. Sorry, I meant thirteen.",
         ("houses", "sorry"), rate=1.15),
    Case("identity-correction", "It was Priya. No, sorry, it was Meena, Priya's sister.",
         ("Priya", "Meena", "sister"), ("no sorry",)),
    Case("fast-visit", "I visited nine houses. Meena's son is five years old and has had a fever for four days.",
         ("Meena", "son", "fever", "four days"), rate=1.18),
    Case("slow-age", "Rani is eleven years old. Her brother is eight.",
         ("Rani", "brother"), rate=0.82),
    Case("noisy-negation", "Sunita has no fever. Her daughter has a cough for two days.",
         ("Sunita", "daughter", "cough", "two days"), ("no fever",), noise_db=15),
    Case("noisy-correction", "There were sixteen households. Actually, there were seventeen.",
         ("households", "actually"), noise_db=15),
    Case("long-visit", "This morning I went to Rampur and visited twelve households. I spoke to Rekha about her "
         "daughter Anjali. Anjali is seven years old. She has had a cough for three days, but no fever. "
         "Rekha said her daughter was eating normally and drinking water.",
         ("Rampur", "Rekha", "daughter", "Anjali", "cough", "drinking water"), ("no fever",), rate=0.97),
    # field vocabulary: facility and programme abbreviations, spoken as letters
    Case("referral-phc", "Her son has had a fever for three days, so I sent him to the PHC.", ("son", "fever", "three days", "PHC")),
    Case("referral-chc", "The baby was not feeding, so we took her to the CHC.", ("baby", "feeding", "CHC"), ("not feeding",)),
    Case("vaccine-anm", "Two children are due for the measles vaccine. The ANM will come on Thursday.",
         ("children", "measles", "vaccine", "ANM")),
    Case("ors", "I gave ORS to the child with diarrhoea.", ("ORS", "child", "diarrhoea")),
    Case("siliguri", "Today I visited five houses in Siliguri.", ("Siliguri", "houses")),
)
NUMBERS = dict(zip(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split(), range(21),
))


def tokens(text: str) -> list[str]:
    # spoken abbreviations: "P.H.C.", "P H C" and "PHC" are the same word
    text = re.sub(r"\b(?:[A-Z]\.?\s?){2,}[A-Z]\b\.?", lambda m: re.sub(r"[.\s]", "", m[0]), text)
    text = text.lower().replace("’", "'").replace("'s", " s")
    text = re.sub(r"\b(?:diarrhea|neighbor)\b", lambda m: {"diarrhea": "diarrhoea", "neighbor": "neighbour"}[m[0]], text)
    return [str(NUMBERS.get(word, word)) for word in re.findall(r"[a-z]+|[0-9]+", text)]


def distance(reference, hypothesis) -> int:
    row = list(range(len(hypothesis) + 1))
    for index, expected in enumerate(reference, 1):
        updated = [index]
        for column, actual in enumerate(hypothesis, 1):
            updated.append(min(row[column] + 1, updated[-1] + 1, row[column - 1] + (expected != actual)))
        row = updated
    return row[-1]


def contains(tokens_: list[str], phrase: str) -> bool:
    wanted = tokens(phrase)
    return any(tokens_[i:i + len(wanted)] == wanted for i in range(len(tokens_) - len(wanted) + 1))


def synthesize(voice: str | None, text: str, tts_url: str, http: httpx.Client) -> bytes:
    if not voice:
        response = http.post(f"{tts_url}/synthesize", json={"lang": "en", "text": text})
        response.raise_for_status()
        return response.content
    with tempfile.TemporaryDirectory() as temporary:
        aiff, wav = (Path(temporary) / name for name in ("speech.aiff", "speech.wav"))
        subprocess.run(["say", "-v", voice, "-o", str(aiff), text], check=True)
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@22050", "-c", "1", str(aiff), str(wav)], check=True)
        return wav.read_bytes()


def generate(directory: Path, tts_url: str, voice: str | None) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=90) as http:
        for case in CASES:
            wav = synthesize(voice, case.reference, tts_url, http)
            with wave.open(io.BytesIO(wav)) as source:
                assert source.getnchannels() == 1 and source.getsampwidth() == 2
                rate = source.getframerate()
                signal = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2") / 32768
            if not len(signal) or not np.any(signal):
                raise RuntimeError(f"speech generator returned no audio for {case.id}")
            positions = np.arange(0, len(signal) - 1, rate * case.rate / 16000)
            signal = np.interp(positions, np.arange(len(signal)), signal)
            if case.noise_db is not None:
                rng = np.random.default_rng(53)
                rms = np.sqrt(np.mean(signal ** 2))
                signal += rng.normal(0, rms / (10 ** (case.noise_db / 20)), len(signal))
            with wave.open(str(directory / f"{case.id}.wav"), "wb") as audio:
                audio.setparams((1, 2, 16000, 0, "NONE", ""))
                audio.writeframes((np.clip(signal, -1, 1) * 32767).astype("<i2").tobytes())


def score(rows: list[dict]) -> dict:
    scored = [(case, tokens(row["text"])) for case, row in zip(CASES, rows) if row["text"] is not None]
    if not scored:
        return {"coverage": f"0/{len(CASES)}", "wer": None, "cer": None}
    expected = [tokens(case.reference) for case, _ in scored]
    actual = [words for _, words in scored]
    reference_chars = ["".join(words) for words in expected]
    actual_chars = ["".join(words) for words in actual]
    numbers = [(list(filter(str.isdigit, ref)), list(filter(str.isdigit, hyp))) for ref, hyp in zip(expected, actual)]
    def phrases(field: str) -> str:
        pairs = [(words, phrase) for case, words in scored for phrase in getattr(case, field)]
        return f"{sum(contains(words, phrase) for words, phrase in pairs)}/{len(pairs)}"

    def exact_sequences(pairs: list[tuple[list[str], list[str]]]) -> str:
        pairs = [(ref, hyp) for ref, hyp in pairs if ref]
        return f"{sum(ref == hyp for ref, hyp in pairs)}/{len(pairs)}"

    times = sorted(row["ms"] for row in rows if row["text"] is not None)
    cues = {"no", "not", "never"}
    negations = [([word for word in ref if word in cues], [word for word in hyp if word in cues])
                 for ref, hyp in zip(expected, actual)]
    return {
        "coverage": f"{len(scored)}/{len(CASES)}",
        "wer": round(sum(distance(ref, hyp) for ref, hyp in zip(expected, actual)) / sum(map(len, expected)), 4),
        "cer": round(sum(distance(ref, hyp) for ref, hyp in zip(reference_chars, actual_chars)) / sum(map(len, reference_chars)), 4),
        "number_sequences_exact": exact_sequences(numbers),
        "number_count_accuracy": round(1 - sum(distance(ref, hyp) for ref, hyp in numbers) / sum(len(ref) for ref, _ in numbers), 4),
        "negation_phrase_recall": phrases("negations"),
        "negation_cue_sequences_exact": exact_sequences(negations),
        "critical_entity_recall": phrases("entities"),
        "median_ms": round(statistics.median(times)),
        "p95_ms": round(float(np.percentile(times, 95))),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--tts-url", default="http://127.0.0.1:8766")
    parser.add_argument("--say-voice", help="Use a local macOS voice instead of the Indic-TTS sidecar")
    engine = parser.add_mutually_exclusive_group()
    engine.add_argument("--backend")
    engine.add_argument("--model")
    args = parser.parse_args()
    if args.prepare:
        generate(args.fixtures, args.tts_url, args.say_voice)
    if not args.backend and not args.model:
        return
    if args.model:
        from faster_whisper import WhisperModel
        model = WhisperModel(args.model, device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)
        from .english import EnglishEngine

        recognizer = EnglishEngine(model)

        def predict(samples):
            return recognizer.transcribe(samples, "en", "")

        predict(prepare((args.fixtures / "households.wav").read_bytes())[0])

    rows = []
    with httpx.Client(timeout=60) as http:
        for case in CASES:
            wav = (args.fixtures / f"{case.id}.wav").read_bytes()
            started = time.perf_counter()
            if args.backend:
                result = http.post(f"{args.backend}/api/transcribe", data={"lang": "en"},
                                   files={"audio": ("case.wav", wav, "audio/wav")})
                text, status = (result.json()["transcript"] if result.is_success else None), result.status_code
            else:
                text = predict(prepare(wav)[0]) or None
                status = 200 if text is not None else 422
            rows.append({"id": case.id, "reference": case.reference, "text": text, "status": status,
                         "ms": round((time.perf_counter() - started) * 1000)})
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps({"engine": args.model or args.backend, "metrics": score(rows),
                      "process_peak_mib": round(rss / (2 ** 20 if sys.platform == "darwin" else 1024)),
                      "cases": rows}, indent=2))


if __name__ == "__main__":
    main()
