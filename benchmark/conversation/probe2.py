import asyncio
from app.lang.packs import load_pack
from app.providers.extract_ollama import OllamaExtractor
from app.engine.validate import validate_visit

REPORTS = [
    ("en", "I visited one house in Newtown. I visited Rahul Das. His mother has a fever."),
    ("bn", "আজ সোনারোপুরে বারোটা বাড়ি গেলাম রহিম ভাইজের মেজের তিন দিন ধরে জ্বর পিএইচসিতে পাঠিয়ে যেছি"),
    ("bn", "আজ সোনারপুরে বারোটা বাড়ি গেলাম। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, পি এইচ সি-তে পাঠিয়েছি।"),
]

async def main():
    ex = OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
    for lang, text in REPORTS:
        pack = load_pack(lang)
        v = await ex.extract(text, pack, "w")
        v.transcript = [text]
        raw = {k: (getattr(v.entries[0], k).value, getattr(v.entries[0], k).evidence) for k in ("person_name", "relation", "patient_name")} if v.entries else None
        vv = validate_visit(v, pack)
        val = {k: (getattr(vv.entries[0], k).value, getattr(vv.entries[0], k).status) for k in ("person_name", "relation", "patient_name")} if vv.entries else None
        print(lang, "| raw:", raw, "| validated:", val)

asyncio.run(main())
