"""Which change moves Gemma: the committed prompt vs the current one, with the current or the committed sick_referral schema."""
import ast, asyncio, sys
import app.providers.extract_ollama as ex
from app.lang.packs import load_pack

head_src = open(sys.argv[1]).read()
HEAD_RULES = next(n.value.value for n in ast.parse(head_src).body
                  if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "EXTRACT_RULES")
CUR_RULES = ex.EXTRACT_RULES
CUR_FIELDS = list(ex.TYPE_FIELDS["sick_referral"])
OLD_FIELDS = [f for f in CUR_FIELDS if f not in ("patient_name", "referred")]
REPORTS = [("hi", "आज रामपुर में एक घर गई। रमेश जी की पत्नी को पाँच महीने का गर्भ है।"),
           ("bn", "আজ সোনারপুরে মনে হয় বারোটা বাড়ি গেলাম, ঠিক মনে নেই। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, ওর বয়স সাত বছর, পি এইচ সি-তে পাঠিয়েছি।")]

async def main():
    extractor = ex.OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
    for label, rules, fields in (("head prompt + old schema", HEAD_RULES.replace("{language}", "{language}"), OLD_FIELDS),
                                 ("head prompt + new schema", HEAD_RULES, CUR_FIELDS),
                                 ("new prompt + old schema", CUR_RULES, OLD_FIELDS),
                                 ("new prompt + new schema", CUR_RULES, CUR_FIELDS)):
        ex.EXTRACT_RULES = rules if "{relations}" in rules else rules
        ex.TYPE_FIELDS["sick_referral"] = fields
        out = []
        for lang, text in REPORTS:
            if "{relations}" not in ex.EXTRACT_RULES:
                # the committed prompt has no {relations} slot: format() ignores the extra argument
                pass
            v = await extractor.extract(text, load_pack(lang), "w")
            e = v.entries[0] if v.entries else None
            out.append((lang, e.type if e else None, e.relation.value if e else None, v.households_visited.confidence))
        print(f"{label:28s}", out, flush=True)
    ex.EXTRACT_RULES, ex.TYPE_FIELDS["sick_referral"] = CUR_RULES, CUR_FIELDS

asyncio.run(main())
