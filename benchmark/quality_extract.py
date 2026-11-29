"""Measure confirmed field quality and timing using the actual local Gemma provider."""

import argparse
import asyncio
import json
import re
import statistics
import time
import unicodedata
from collections import Counter
from pathlib import Path

from app.engine.planner import plan_next
from app.engine.validate import validate_visit
from app.lang.normalize import normalize
from app.lang.packs import load_pack
from app.providers.base import ProviderError
from app.providers.extract_ollama import OllamaExtractor
from app.schemas import ENTRY_FIELDS, Field, Visit


EXTRA_CASES = (
    ("en", "two-patients",
     "I visited two houses in Newtown. Rahul Das's mother has a fever. She is 60 years old and I referred her to the PHC. "
     "Aman Sen's daughter has a cough. She is 7 years old and I referred her to the CHC.",
     {"village": "Newtown", "households_visited": 2, "entries": [
         {"type": "sick_referral", "person_name": "Rahul Das", "relation": "mother", "symptoms": "fever",
          "age_years": 60, "referred_to": "PHC"},
         {"type": "sick_referral", "person_name": "Aman Sen", "relation": "daughter", "symptoms": "cough",
          "age_years": 7, "referred_to": "CHC"},
     ]}, "readback"),
    ("en", "english-uncertain",
     "Today I went to Newtown and visited about seven houses. Someone at Rahul Das's house has a fever.",
     {"village": "Newtown", "households_visited": None, "entries": [
         {"type": "sick_referral", "person_name": "Rahul Das", "symptoms": "fever"},
     ]}, "households_visited"),
    ("en", "english-direct",
     "I visited one house in Newtown. I visited Rahul Das today. He is 25 years old and has a fever.",
     {"village": "Newtown", "households_visited": 1, "entries": [
         {"type": "sick_referral", "person_name": "Rahul Das", "relation": "self", "symptoms": "fever", "age_years": 25},
     ]}, "referred_to"),
    ("hi", "hindi-hedged-age",
     "आज रामपुर में बारह घर गई। रेखा की बेटी को खांसी है, उम्र शायद 7 साल है, उसे पी एच सी भेजा।",
     {"village": "रामपुर", "households_visited": 12, "entries": [
         {"type": "sick_referral", "person_name": "रेखा", "relation": "daughter", "symptoms": "खांसी", "referred_to": "PHC"},
     ]}, "age_years"),
    ("bn", "bengali-denied-symptom",
     "আজ সোনারপুরে বারোটা বাড়ি গিয়েছি। রিনার মেয়ের কাশি আছে। জ্বর নেই। ওর বয়স সাত বছর, হাসপাতালে পাঠিয়েছি।",
     {"village": "সোনারপুর", "households_visited": 12, "entries": [
         {"type": "sick_referral", "person_name": "রিনা", "relation": "daughter", "symptoms": "কাশি",
          "age_years": 7, "referred_to": "হাসপাতালে"},
     ]}, "readback"),
)
PROMPT_CASES = (
    ("en", "digit-households",
     "Today I visited 12 households in Rampur. I visited Rahul Das. He is 25 years old and has a fever.",
     {"village": "Rampur", "households_visited": 12, "entries": [
         {"type": "sick_referral", "person_name": "Rahul Das", "relation": "self", "symptoms": "fever", "age_years": 25},
     ]}, "referred_to"),
    ("hi", "digit-referral",
     "आज रामपुर में 8 घर गई। गीता की बेटी को 2 दिन से दस्त है, उसकी उम्र 7 साल है, सी एच सी भेजा।",
     {"village": "रामपुर", "households_visited": 8, "entries": [
         {"type": "sick_referral", "person_name": "गीता", "relation": "daughter", "symptoms": "दस्त",
          "duration_days": 2, "age_years": 7, "referred_to": "CHC"},
     ]}, "readback"),
    ("bn", "digit-vaccine",
     "আজ সোনারপুরে ৮টা বাড়ি গেছি। ২টা শিশুর হামের টিকা বাকি।",
     {"village": "সোনারপুর", "households_visited": 8, "entries": [
         {"type": "vaccine_due", "vaccine": "measles", "count": 2},
     ]}, "readback"),
)


class MeasuredOllama(OllamaExtractor):
    timing: dict
    compact_numeric_context = False

    async def _chat(self, system, user, schema, json_schema=None):
        if self.compact_numeric_context:
            original, sep, annotation = user.partition("\n\n(The same words with numbers written as digits")
            if sep:
                seen = [int("".join(str(unicodedata.decimal(c)) for c in word)) for word in re.findall(r"\d+", original)]
                normalized = [int(word) for word in re.findall(r"\d+", annotation)]
                if seen == normalized:
                    user = original
        return await super()._chat(system, user, schema, json_schema)

    def _client(self, timeout):
        client = super()._client(timeout)
        client.event_hooks["response"].append(self._reading)
        return client

    async def _reading(self, response):
        if response.request.url.path == "/api/chat" and response.is_success:
            await response.aread()
            payload = response.json()
            self.timing = {key: payload.get(key) for key in (
                "total_duration", "load_duration", "prompt_eval_count", "prompt_eval_duration", "eval_count", "eval_duration",
            )}


def same(value, wanted, pack):
    return value is not None and wanted is not None and normalize(str(value), pack) == normalize(str(wanted), pack)


def slot_rows(expected: dict, visit: Visit, pack):
    entries = list(visit.entries)
    for field in ("village", "households_visited"):
        yield field, expected.get(field), getattr(visit, field)
    for wanted in expected["entries"]:
        choices = [entry for entry in entries if entry.type == wanted["type"]]
        if choices:
            # Match by person and relationship before comparing their clinical fields.
            entry = max(choices, key=lambda candidate: sum(
                weight for field, weight in (("person_name", 4), ("relation", 2), ("vaccine", 1))
                if same(getattr(candidate, field).value, wanted.get(field), pack)
            ))
            entries.remove(entry)
        else:
            entry = None
        for field in ENTRY_FIELDS:
            yield field, wanted.get(field), getattr(entry, field) if entry else Field()
    for entry in entries:
        for field in ENTRY_FIELDS:
            yield field, None, getattr(entry, field)


def score_fields(expected, visit, pack, *, validated=True):
    counts = Counter(tp=0, fp=0, fn=0, unsupported=0, unknown_slots=0, predicted=0)
    fields = {}
    for name, wanted, field in slot_rows(expected, visit, pack):
        group = fields.setdefault(name, Counter(expected=0, exact=0))
        available = field.value is not None and (not validated or field.status == "confirmed")
        matching = available and same(field.value, wanted, pack)
        counts["predicted"] += available
        if wanted is None:
            counts["unknown_slots"] += 1
            counts["unsupported"] += available
        else:
            group["expected"] += 1
            group["exact"] += matching
        counts["tp"] += matching
        counts["fp"] += available and not matching
        counts["fn"] += wanted is not None and not matching
    return dict(counts), {key: dict(value) for key, value in fields.items()}


def metrics(rows):
    totals = sum((Counter(row["confirmed"]) for row in rows), Counter())
    raw = sum((Counter(row["raw"]) for row in rows), Counter())
    tp, fp, fn = (totals[key] for key in ("tp", "fp", "fn"))
    n = len(rows)
    fields = {}
    for row in rows:
        for name, values in row["fields"].items():
            fields.setdefault(name, Counter()).update(values)
    known_next = [row for row in rows if row["expected_next"]]
    return {
        "cases": n, "schema_valid": sum(row["valid"] for row in rows),
        "precision": round(tp / (tp + fp), 4) if tp + fp else None,
        "recall": round(tp / (tp + fn), 4) if tp + fn else None,
        "f1": round(2 * tp / (2 * tp + fp + fn), 4) if tp + fp + fn else None,
        "raw_unsupported": [raw["unsupported"], raw["predicted"]],
        "confirmed_unsupported": [totals["unsupported"], totals["predicted"]],
        "fields": {name: [counts["exact"], counts["expected"]] for name, counts in fields.items() if counts["expected"]},
        "next_step": [sum(row["next"] == row["expected_next"] for row in known_next), len(known_next)],
        **{f"{key}_p50": round(statistics.median(row[key] for row in rows), 2)
           for key in ("model_ms", "validation_ms", "planning_ms")},
    }


async def run(args):
    ollama = MeasuredOllama(args.ollama, args.model)
    ollama.compact_numeric_context = args.compact_numeric_context
    rows = []
    cases = [(lang, case.id, case.transcript, case.expected, None)
             for lang in ("hi", "bn", "en") for case in load_pack(lang).cases] + list(EXTRA_CASES)
    if args.prompt_screen:
        cases = PROMPT_CASES
    for lang, key, transcript, expected, expected_next in cases:
        if args.case and key not in args.case:
            continue
        pack = load_pack(lang)
        ollama.timing = {}
        then = time.perf_counter()
        try:
            raw = await ollama.extract(transcript, pack, "synthetic-quality-run")
            valid = True
        except ProviderError:
            raw, valid = Visit(worker_id="synthetic-quality-run", language=lang), False
        model_ms = (time.perf_counter() - then) * 1000
        raw.transcript = [transcript]
        then = time.perf_counter()
        visit = validate_visit(raw, pack)
        validation_ms = (time.perf_counter() - then) * 1000
        then = time.perf_counter()
        next_step = plan_next(visit, pack, None, None)
        planning_ms = (time.perf_counter() - then) * 1000
        happened = next_step.path.rsplit("/", 1)[-1] if next_step.path else next_step.kind
        confirmed, fields = score_fields(expected, visit, pack)
        rows.append({"id": key, "lang": lang, "valid": valid, "confirmed": confirmed, "fields": fields,
                     "raw": score_fields(expected, raw, pack, validated=False)[0],
                     "model_ms": round(model_ms, 2), "validation_ms": round(validation_ms, 2), "planning_ms": round(planning_ms, 2),
                     "ollama": ollama.timing, "next": happened, "expected_next": expected_next,
                     "entries": [{name: entry[name] for name in ("type", *ENTRY_FIELDS)
                                  if name == "type" or entry[name]["value"] is not None}
                                 for entry in visit.model_dump()["entries"]]})
        print(f"{key} {confirmed['tp']} correct {confirmed['fp']} wrong {confirmed['fn']} missed · {happened} · {model_ms:.0f} ms",
              flush=True)
    result = {"model": args.model, "synthetic": True, "compact_numeric_context": args.compact_numeric_context,
              "summary": metrics(rows), "cases": rows}
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama", default="http://127.0.0.1:11434")
    parser.add_argument("--model", default="gemma4:latest")
    parser.add_argument("--case", action="append")
    parser.add_argument("--prompt-screen", action="store_true", help="Use the fixed three-case numeric prompt screen")
    parser.add_argument("--compact-numeric-context", action="store_true", help="Test omitting a number hint that adds no digits")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
