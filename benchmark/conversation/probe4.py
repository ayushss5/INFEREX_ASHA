import asyncio
from app.lang.packs import load_pack
from app.providers.extract_ollama import OllamaExtractor
from app.engine.validate import validate_visit

REPORTS = [
    ("hi", "आज रामपुर में एक घर गई। रमेश जी की पत्नी को पाँच महीने का गर्भ है।"),
    ("bn", "আজ সোনারপুরে মনে হয় বারোটা বাড়ি গেলাম, ঠিক মনে নেই। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, ওর বয়স সাত বছর, পি এইচ সি-তে পাঠিয়েছি।"),
    ("bn", "আজ লক্ষ্মীপুরে আটটা বাড়ি গেলাম। গীতার মেয়ের দুই দিন ধরে পেট খারাপ, সি এইচ সি-তে পাঠিয়েছি।"),
    ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম। রাহুলের গতকাল থেকে জ্বর, বয়স 30 বছর।"),
    ("hi", "आज रामपुर में एक घर गई। राहुल को कल से बुखार है, उम्र 30 साल।"),
    ("en", "Today I visited one house in Rampur. Rahul is unwell with a cough. He is 30 years old."),
    ("en", "I visited one house in Newtown. I visited Rahul Das. His mother has a fever."),
    ("bn", "আজ সোনারোপুরে বারোটা বাড়ি গেলাম রহিম ভাইজের মেজের তিন দিন ধরে জ্বর পিএইচসিতে পাঠিয়ে যেছি"),
    ("en", "Today I visited one house in Rampur. Ramesh ji's son Rahul has had a fever for three days and I referred him to the PHC. His daughter Priya has had a cough for two days and was not referred. Rahul is 7 years old."),
]

async def main():
    ex = OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
    for lang, text in REPORTS:
        pack = load_pack(lang)
        v = await ex.extract(text, pack, "w")
        v.transcript = [text]
        vv = validate_visit(v, pack)
        hh = v.households_visited
        print(lang, text[-38:], "| houses", (hh.value, hh.confidence), "|",
              [(e.type, {k: f"{getattr(e, k).value}[{getattr(e, k).status[0]}]" for k in ("person_name", "relation", "patient_name", "referred", "referred_to")}) for e in vv.entries], flush=True)

asyncio.run(main())
