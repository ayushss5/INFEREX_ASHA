"""Which of this session's EXTRACT_RULES additions makes Gemma drop the Hindi anonymous illness entry? Each change is
applied alone to the committed prompt; 3 runs per variant."""
import ast, asyncio, sys
import app.providers.extract_ollama as ex
from app.lang.packs import load_pack

HEAD = next(n.value.value for n in ast.parse(open(sys.argv[1]).read()).body
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "EXTRACT_RULES")
CUR = ex.EXTRACT_RULES
seg = lambda text, a, b: text[text.index(a):text.index(b)].rstrip("\n")
NAMES_OLD = "- Copy people's names and village names exactly as spoken. Never translate or invent a name."
NAMES_NEW = seg(CUR, "- Copy people's names", "- person_name is the named person")
REL_OLD = "- relation is one of: son, daughter, wife, husband, mother, father, grandson, granddaughter, daughter_in_law."
DUR_REF = seg(CUR, "- duration_days:", "- Facility names:")
TYPES_OLD = "sick_referral (person_name, relation, age_years, symptoms, duration_days, referred_to), home_visit."
TYPES_NEW = "sick_referral (person_name, relation, age_years, symptoms, duration_days, referred, referred_to), home_visit."
assert NAMES_OLD in HEAD and REL_OLD in HEAD and TYPES_OLD in HEAD and TYPES_NEW in CUR
N = lambda t: t.replace(NAMES_OLD, NAMES_NEW)
D = lambda t: t.replace(REL_OLD, REL_OLD + "\n" + DUR_REF)
T = lambda t: t.replace(TYPES_OLD, TYPES_NEW)
VARIANTS = {"names+duration": D(N(HEAD)), "names+types": T(N(HEAD)), "duration+types": T(D(HEAD)),
            "all three": T(D(N(HEAD))), "current": CUR}
print("all three == current (hi):", T(D(N(HEAD))).replace("{relations}", "x") == CUR.replace("{relations}", "x"))
TEXT = "आज रामपुर में एक घर गई। घर में किसी को बुखार है।"

async def main():
    extractor = ex.OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
    for label, rules in VARIANTS.items():
        ex.EXTRACT_RULES = rules
        runs = []
        for _ in range(3):
            v = await extractor.extract(TEXT, load_pack("hi"), "w")
            runs.append("+".join(e.type for e in v.entries) or "none")
        print(f"{label:20s} {runs}", flush=True)

asyncio.run(main())
