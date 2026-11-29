"""Ask real Gemma to extract a few Bengali/Hindi reports and print the raw sick_referral fields."""
import asyncio, sys
from app.lang.packs import load_pack
from app.providers.extract_ollama import OllamaExtractor

REPORTS = [
    ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুলের গতকাল থেকে জ্বর, বয়স 30 বছর।"),
    ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুলের তিন দিন ধরে জ্বর।"),
    ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুল অসুস্থ, তিন দিন ধরে জ্বর।"),
    ("hi", "आज रामपुर में एक घर गई। राहुल को कल से बुखार है, उम्र 30 साल।"),
]

async def main():
    ex = OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
    for lang, text in REPORTS:
        v = await ex.extract(text, load_pack(lang), "w")
        for e in v.entries:
            print(lang, text[-40:], "|", e.type, {k: (getattr(e, k).value, getattr(e, k).evidence) for k in ("person_name", "relation", "patient_name", "symptoms", "duration_days", "age_years")})

asyncio.run(main())
