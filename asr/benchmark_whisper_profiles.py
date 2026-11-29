"""Compare decoding profiles on the same cached English model and identical WAVs."""

import argparse
import json
import resource
import sys
import time
from pathlib import Path

from .audio import prepare
from .benchmark_english import distance
from .benchmark_quality import contains_phrase, fixtures, summary, words
from .english import EnglishEngine, load_english


PROFILES = {
    "current": {},
    "beam3": {"beam_size": 3},
    "fever_hint": {"extra_hotwords": "fever"},
}
SCREEN = {"households", "patient", "no-fever", "mixed-negation", "count-correction", "referral-chc", "vaccine-anm", "ors"}


class ProfilingModel:
    def __init__(self, model, options):
        self.model = model
        self.options = options.copy()
        self.extra_hotwords = self.options.pop("extra_hotwords", "")

    def transcribe(self, samples, **kwargs):
        if self.extra_hotwords:
            kwargs["hotwords"] += ", " + self.extra_hotwords
        return self.model.transcribe(samples, **(kwargs | self.options))


def run(args):
    at = time.perf_counter()
    loaded = load_english()
    load_ms = round((time.perf_counter() - at) * 1000, 2)
    profiles = args.profile or list(PROFILES)
    engines = {name: EnglishEngine(ProfilingModel(loaded.model, PROFILES[name])) for name in profiles}
    warmup, _ = prepare((args.fixtures / "no-fever.wav").read_bytes())
    at = time.perf_counter()
    loaded.transcribe(warmup, "en", "")
    first_ms = round((time.perf_counter() - at) * 1000, 2)
    readings = {name: [] for name in profiles}
    cases = [case for case in fixtures() if case[0] == "en" and (args.full or case[1] in SCREEN)]
    for index, (group, key, reference, checks, _, _) in enumerate(cases):
        samples, seconds = prepare((args.fixtures / f"{key}.wav").read_bytes())
        # Rotate the order so individual profiles do not consistently see the first prompt on warmed CPU caches.
        order = profiles[index % len(profiles):] + profiles[:index % len(profiles)]
        for name in order:
            at = time.perf_counter()
            text = engines[name].transcribe(samples, "en", "")
            ms = (time.perf_counter() - at) * 1000
            ref, hyp = words(reference, group), words(text, group)
            readings[name].append({
                "id": key, "group": group, "reference": reference, "text": text, "ms": round(ms, 2),
                "rtf": round(ms / (seconds * 1000), 4), "word_errors": distance(ref, hyp), "word_count": len(ref),
                "character_errors": distance("".join(ref), "".join(hyp)), "character_count": len("".join(ref)),
                "critical": {tag: [contains_phrase(hyp, phrase, group) for phrase in phrases] for tag, phrases in checks.items()
                             if phrases},
            })
        print(key, flush=True)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    result = {"synthetic": True, "load_ms": load_ms, "first_inference_ms": first_ms,
              "peak_process_mib": round(rss / (2**20 if sys.platform == "darwin" else 1024)),
              "profiles": {name: {"summary": summary(rows)["en"], "cases": rows} for name, rows in readings.items()}}
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({name: data["summary"] for name, data in result["profiles"].items()}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("--profile", action="append", choices=tuple(PROFILES))
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    run(parser.parse_args())
