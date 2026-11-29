import asyncio, sys
from app.lang.packs import load_pack
from app.providers.extract_ollama import OllamaExtractor

REPORTS = [
    ("bn", "আজ লক্ষ্মীপুরে আটটা বাড়ি গেলাম। গীতার মেয়ের দুই দিন ধরে পেট খারাপ, সি এইচ সি-তে পাঠিয়েছি।"),
    ("hi", "आज रामपुर में एक घर गई। रमेश जी की पत्नी को पाँच महीने का गर्भ है।"),
    ("bn", "আজ সোনারপুরে মনে হয় বারোটা বাড়ি গেলাম, ঠিক মনে নেই। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, ওর বয়স সাত বছর, পি এইচ সি-তে পাঠিয়েছি।"),
]

async def main():
    ex = OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
    for lang, text in REPORTS:
        v = await ex.extract(text, load_pack(lang), "w")
        hh = v.households_visited
        print(lang, "houses:", (hh.value, hh.evidence, hh.confidence), "|",
              [(e.type, {k: (getattr(e, k).value, getattr(e, k).evidence) for k in ("person_name", "relation", "patient_name")}) for e in v.entries])

asyncio.run(main())
