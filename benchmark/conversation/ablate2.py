import ast, asyncio, sys
import app.providers.extract_ollama as ex
from app.lang.packs import load_pack

head_src = open(sys.argv[1]).read()
HEAD = next(n.value.value for n in ast.parse(head_src).body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "EXTRACT_RULES")
CUR = ex.EXTRACT_RULES
NAMES_OLD = "- Copy people's names and village names exactly as spoken. Never translate or invent a name."
NAMES_NEW = CUR[CUR.index("- Copy people's names"):CUR.index("- person_name is the named person")].rstrip("\n")
PN_OLD = "  is the patient's relation to them (son, mother)."
PN_NEW = CUR[CUR.index("  is the patient's relation to them (son, mother)."):CUR.index('- "evidence" is the SHORTEST')].rstrip("\n")
REL_OLD = "- relation is one of: son, daughter, wife, husband, mother, father, grandson, granddaughter, daughter_in_law."
DUR_REF = CUR[CUR.index("- duration_days:"):CUR.index("- Facility names:")].rstrip("\n")
TYPES_OLD = "sick_referral (person_name, relation, age_years, symptoms, duration_days, referred_to), home_visit."
TYPES_NEW = "sick_referral (person_name, relation, patient_name, age_years, symptoms, duration_days, referred, referred_to),\nhome_visit."
VARIANTS = {
    "head": HEAD,
    "+names": HEAD.replace(NAMES_OLD, NAMES_NEW),
    "+patient_name": HEAD.replace(PN_OLD, PN_NEW),
    "+duration/referred": HEAD.replace(REL_OLD, REL_OLD + "\n" + DUR_REF),
    "+types": HEAD.replace(TYPES_OLD, TYPES_NEW),
}
REPORTS = [("hi", "आज रामपुर में एक घर गई। रमेश जी की पत्नी को पाँच महीने का गर्भ है।"),
           ("bn", "আজ সোনারপুরে মনে হয় বারোটা বাড়ি গেলাম, ঠিক মনে নেই। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, ওর বয়স সাত বছর, পি এইচ সি-তে পাঠিয়েছি।")]

async def main():
    extractor = ex.OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
    for label, rules in VARIANTS.items():
        assert rules != HEAD or label == "head", label
        ex.EXTRACT_RULES = rules
        out = []
        for lang, text in REPORTS:
            v = await extractor.extract(text, load_pack(lang), "w")
            e = v.entries[0] if v.entries else None
            out.append((lang, e.relation.value if e else None, v.households_visited.value, v.households_visited.confidence))
        print(f"{label:20s}", out, flush=True)
    ex.EXTRACT_RULES = CUR

asyncio.run(main())
