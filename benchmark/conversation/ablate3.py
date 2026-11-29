"""Does the current prompt drop the Hindi "someone in the house has a fever" entry? Committed vs current, 4 runs each."""
import ast, asyncio, sys
import app.providers.extract_ollama as ex
from app.lang.packs import load_pack

head_src = open(sys.argv[1]).read()
HEAD = next(n.value.value for n in ast.parse(head_src).body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "EXTRACT_RULES")
CUR = ex.EXTRACT_RULES
REPORTS = [("hi", "आज रामपुर में एक घर गई। घर में किसी को बुखार है।"),
           ("bn", "আজ সোনারপুরে একটা বাড়ি গেলাম। বাড়িতে কারও জ্বর।"),
           ("en", "Today I visited one house in Rampur. Someone in the house has a fever.")]

async def main():
    extractor = ex.OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
    for label, rules in (("committed", HEAD), ("current", CUR)):
        ex.EXTRACT_RULES = rules
        for lang, text in REPORTS:
            got = []
            for _ in range(4):
                v = await extractor.extract(text, load_pack(lang), "w")
                got.append([(e.type, e.symptoms.value) for e in v.entries])
            print(f"{label:10s} {lang}", got, flush=True)
    ex.EXTRACT_RULES = CUR

asyncio.run(main())
