"""Evaluate the local speech path against a fixed fictional multilingual corpus."""

import argparse
import hashlib
import io
import json
import re
import time
import unicodedata
import wave
from collections import defaultdict
from pathlib import Path

import httpx
import numpy as np

from .audio import TARGET_RATE, resample
from .benchmark_english import CASES as ENGLISH, distance, tokens as english_tokens


# Phrase groups are scored independently. Each tuple gives alternative spellings of the same spoken fact.
INDIC = [
    ("hi", "hi-count", "आज तेरह जून को मैंने रामपुर में बारह घर देखे।",
     {"place": ["रामपुर"], "number": ["बारह|12"], "date": ["तेरह जून|13 जून"]}),
    ("hi", "hi-age", "मीना की बेटी सात साल की है। उसे तीन दिन से खाँसी है लेकिन बुखार नहीं है।",
     {"name": ["मीना"], "relationship": ["बेटी"], "age": ["सात साल|7 साल"], "duration": ["तीन दिन|3 दिन"],
      "negation": ["बुखार नहीं"], "term": ["खाँसी|खांसी"]}),
    ("hi", "hi-programme", "आंगनवाड़ी में आशा और ए एन एम ने टीकाकरण की तारीख बताई।",
     {"term": ["आंगनवाड़ी|आँगनवाड़ी", "आशा", "ए एन एम|एएनएम|ANM", "टीकाकरण"]}),
    ("hi", "hi-correction", "सोलह घर गए। नहीं, सत्रह घर गए।",
     {"number": ["सोलह|16", "सत्रह|17"], "negation": ["नहीं"]}),
    ("hi-en", "hi-mix", "रीना की माँ को fever नहीं है। मैंने उन्हें पी एच सी भेजा।",
     {"name": ["रीना"], "negation": ["fever नहीं|फीवर नहीं"], "term": ["पी एच सी|पीएचसी|PHC"]}),
    ("hi-en", "hi-mix-vaccine", "दो बच्चों की measles vaccine बाकी है। ए एन एम ने तारीख बताई।",
     {"number": ["दो|2"], "term": ["measles vaccine|मीजल्स वैक्सीन|मीज़ल्स वैक्सीन", "ए एन एम|एएनएम|ANM"]}),
    ("bn", "bn-count", "আজ তেরো জুন আমি লক্ষ্মীপুরে বারোটা বাড়ি গিয়েছি।",
     {"place": ["লক্ষ্মীপুরে"], "number": ["বারোটা|12টা"], "date": ["তেরো জুন|13 জুন"]}),
    ("bn", "bn-age", "মীনার মেয়ের বয়স সাত বছর। তিন দিন ধরে কাশি আছে, জ্বর নেই।",
     {"name": ["মীনার"], "relationship": ["মেয়ের"], "age": ["সাত বছর|7 বছর"], "duration": ["তিন দিন|3 দিন"],
      "negation": ["জ্বর নেই"], "term": ["কাশি"]}),
    ("bn", "bn-programme", "আশা আর এ এন এম অঙ্গনওয়াড়িতে টিকার তারিখ জানিয়েছেন।",
     {"term": ["আশা", "এ এন এম|এএনএম|ANM", "অঙ্গনওয়াড়িতে", "টিকার"]}),
    ("bn", "bn-correction", "ষোলোটা বাড়ি গিয়েছি। না, সতেরোটা বাড়ি গিয়েছি।",
     {"number": ["ষোলোটা|16টা", "সতেরোটা|17টা"], "negation": ["না"]}),
    ("bn-en", "bn-mix", "রিনার মায়ের fever নেই। আমি ওঁকে পি এইচ সি পাঠিয়েছি।",
     {"name": ["রিনার"], "negation": ["fever নেই|ফিভার নেই"], "term": ["পি এইচ সি|পিএইচসি|PHC"]}),
    ("bn-en", "bn-mix-vaccine", "দুটো শিশুর measles vaccine বাকি। এ এন এম তারিখ বলেছেন।",
     {"number": ["দুটো|2টো"], "term": ["measles vaccine|মিজলস ভ্যাকসিন|মিজলস ভ্যাক্সিন", "এ এন এম|এএনএম|ANM"]}),
]

ENGLISH_TAGS = {
    "households": {"place": ["Rampur"], "number": ["twelve"]},
    "patient": {"name": ["Anjali"], "age": ["seven years old"]},
    "relationship": {"name": ["Ravi", "Kamala"], "relationship": ["husband", "mother"]},
    "duration": {"duration": ["three days", "two weeks"], "term": ["diarrhoea"]},
    "contrast": {"term": ["headache", "fever"]},
    "count-correction": {"number": ["fifteen", "thirteen"]},
    "fast-visit": {"name": ["Meena"], "number": ["nine"], "age": ["five years old"], "duration": ["four days"]},
    "slow-age": {"name": ["Rani"], "age": ["eleven years old"]},
    "referral-phc": {"term": ["PHC"]},
    "referral-chc": {"term": ["CHC"]},
    "vaccine-anm": {"term": ["ANM", "measles vaccine"], "date": ["Thursday"]},
    "ors": {"term": ["ORS"]},
    "siliguri": {"place": ["Siliguri"]},
}


def fixtures():
    for case in ENGLISH:
        yield ("en", case.id, case.reference,
               {"entity": case.entities, "negation": case.negations, **ENGLISH_TAGS.get(case.id, {})},
               case.rate, case.noise_db)
    for group, key, reference, checks in INDIC:
        yield group, key, reference, checks, 1.0, None


def words(text, group):
    if group == "en":
        return english_tokens(text)
    text = unicodedata.normalize("NFKC", text).casefold()
    chars = []
    for ch in text:
        if ch.isdecimal():
            chars.append(str(unicodedata.decimal(ch)))
        else:
            chars.append(ch if unicodedata.category(ch)[0] in "LMN" else " ")
    return "".join(chars).split()


def contains_phrase(tokens, phrase, group):
    wanted = words(phrase, group)
    return bool(wanted) and any(tokens[i:i + len(wanted)] == wanted for i in range(len(tokens) - len(wanted) + 1))


def rating(values):
    return {
        "p50_ms": round(float(np.median(values)), 2) if values else None,
        "p95_ms": round(float(np.percentile(values, 95)), 2) if len(values) >= 20 else None,
        "p99_ms": round(float(np.percentile(values, 99)), 2) if len(values) >= 100 else None,
    }


def write_audio(path, wav, rate_factor, noise_db):
    # Freeze the generated signal before changing any decoder or model settings.
    with wave.open(io.BytesIO(wav)) as source:
        if source.getnchannels() != 1 or source.getsampwidth() != 2:
            raise ValueError("expected a mono PCM16 recording")
        rate = source.getframerate()
        signal = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2").astype(float)
    if not len(signal) or not np.any(signal):
        raise ValueError(f"no speech generated for {path.stem}")
    if rate_factor != 1:
        signal = np.interp(np.arange(0, len(signal) - 1, rate_factor), np.arange(len(signal)), signal)
    if rate != TARGET_RATE:
        signal = resample(signal.astype(np.float32) / 32768, rate) * 32768
    if noise_db is not None:
        rng = np.random.default_rng(53)
        rms = np.sqrt(np.mean(signal ** 2))
        signal += rng.normal(0, rms / (10 ** (noise_db / 20)), len(signal))
    with wave.open(str(path), "wb") as output:
        output.setparams((1, 2, TARGET_RATE, 0, "NONE", ""))
        output.writeframes(np.clip(signal, -32768, 32767).astype("<i2").tobytes())


def evaluate(http, args):
    rows = []
    for group, key, reference, checks, rate, noise in fixtures():
        if args.group and group not in args.group:
            continue
        lang = group.split("-", 1)[0]
        path = args.fixtures / f"{key}.wav"
        if args.prepare and not path.exists():
            response = http.post(f"{args.tts}/synthesize", json={"lang": lang, "text": reference})
            response.raise_for_status()
            write_audio(path, response.content, rate, noise)
        if not args.url:
            continue
        audio = path.read_bytes()
        with wave.open(io.BytesIO(audio)) as source:
            seconds = source.getnframes() / source.getframerate()
        data = {"lang": lang}
        if args.decoder and lang != "en":
            data["decoder"] = args.decoder
        endpoint = "/transcribe" if args.sidecar else "/api/transcribe"
        start = time.perf_counter()
        response = http.post(args.url.rstrip("/") + endpoint, data=data, files={"audio": ("case.wav", audio, "audio/wav")})
        ms = (time.perf_counter() - start) * 1000
        payload = response.json() if response.is_success else {}
        text = payload.get("text" if args.sidecar else "transcript") or ""
        ref, hyp = words(reference, group), words(text, group)
        ref_chars, hyp_chars = "".join(ref), "".join(hyp)
        critical = {
            tag: [any(contains_phrase(hyp, candidate, group) for candidate in phrase.split("|")) for phrase in phrases]
            for tag, phrases in checks.items() if phrases
        }
        rows.append({"id": key, "group": group, "reference": reference, "text": text, "status": response.status_code,
                     "review": payload.get("review", []),
                     "server_timing": {name: float(value) for name, value in re.findall(
                         r"(\w+);dur=([\d.]+)", response.headers.get("server-timing", "")
                     )},
                     "route": payload.get("provider", payload.get("lang")), "ms": round(ms, 2), "rtf": round(ms / (seconds * 1000), 4),
                     "audio_seconds": round(seconds, 3), "sha256": hashlib.sha256(audio).hexdigest(),
                     "word_errors": distance(ref, hyp), "word_count": len(ref), "character_errors": distance(ref_chars, hyp_chars),
                     "character_count": len(ref_chars), "critical": critical})
    return rows


def summary(rows):
    results = {}
    for group in dict.fromkeys(row["group"] for row in rows):
        cases = [row for row in rows if row["group"] == group]
        counts = defaultdict(list)
        for row in cases:
            for name, hits in row["critical"].items():
                counts[name].extend(hits)
        results[group] = {
            "transcripts": sum(bool(r["text"]) for r in cases), "cases": len(cases),
            "wer": round(sum(r["word_errors"] for r in cases) / sum(r["word_count"] for r in cases), 4),
            "cer": round(sum(r["character_errors"] for r in cases) / sum(r["character_count"] for r in cases), 4),
            "critical": {name: [sum(hits), len(hits)] for name, hits in counts.items()},
            "median_rtf": round(float(np.median([r["rtf"] for r in cases])), 4),
            **rating([r["ms"] for r in cases]),
        }
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--tts", default="http://127.0.0.1:8766")
    parser.add_argument("--url")
    parser.add_argument("--sidecar", action="store_true")
    parser.add_argument("--decoder", choices=("ctc", "rnnt"))
    parser.add_argument("--group", action="append", choices=("en", "hi", "bn", "hi-en", "bn-en"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.decoder and not args.sidecar:
        parser.error("selecting an Indic decoder requires the sidecar endpoint")
    if args.prepare:
        args.fixtures.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120) as http:
        rows = evaluate(http, args)
    result = {"synthetic": True, "endpoint": args.url, "decoder": args.decoder, "summary": summary(rows), "cases": rows}
    if args.out:
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
