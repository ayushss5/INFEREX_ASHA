"""Gemma extraction time with the sick_referral schema before (6 fields) and after (8 fields: + patient_name, referred).
Same prompt otherwise; alternating order so model warm-up does not favour one variant. No repository files change."""
import asyncio
import statistics
import time

import app.providers.extract_ollama as ex
from app.lang.packs import load_pack

REPORTS = [
    ("en", "Today I visited one house in Rampur. Rahul has had a fever for four days. I referred Rahul to the PHC. He is 30 years old."),
    ("hi", "आज रामपुर में एक घर गई। राहुल को तीन दिन से बुखार है, पी एच सी भेजा। उम्र 30 साल।"),
    ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুলের তিন দিন ধরে জ্বর, পি এইচ সি-তে পাঠিয়েছি। বয়স 30 বছর।"),
]
AFTER = list(ex.TYPE_FIELDS["sick_referral"])
BEFORE = [f for f in AFTER if f not in ("patient_name", "referred")]


async def main():
    extractor = ex.OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
    times = {"before": [], "after": []}
    for round_ in range(2):
        for lang, text in REPORTS:
            for variant in (("before", "after") if round_ % 2 == 0 else ("after", "before")):
                ex.TYPE_FIELDS["sick_referral"] = BEFORE if variant == "before" else AFTER
                at = time.perf_counter()
                await extractor.extract(text, load_pack(lang), "w")
                times[variant].append(time.perf_counter() - at)
    ex.TYPE_FIELDS["sick_referral"] = AFTER
    for variant, values in times.items():
        print(variant, f"n={len(values)} median={statistics.median(values):.2f}s mean={statistics.mean(values):.2f}s")


asyncio.run(main())
