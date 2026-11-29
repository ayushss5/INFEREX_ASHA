"""The Hindi houses correction at the read-back, 5 fresh flows each with: committed turn prompt + committed record
summary, and the current ones. Only Gemma's raw ops are compared (paths and values)."""
import ast, asyncio, sys, tempfile
from fastapi.testclient import TestClient
import app.providers.extract_ollama as ex
from app.config import Settings
from app.lang.packs import load_pack
from app.main import create_app
from app.schemas import ENTRY_FIELDS, Visit

tree = ast.parse(open(sys.argv[1]).read())
HEAD_TURN = next(n.value.value for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "TURN_RULES")
def head_summary(visit):
    lines = [f"- village = {visit.village.value}", f"- households_visited = {visit.households_visited.value}"]
    for e in visit.entries:
        for f in ENTRY_FIELDS:
            val = getattr(e, f).value
            if val is not None or f in ("age_years", "person_name") or (f == "relation" and e.type == "sick_referral"):
                lines.append(f"- entries/{e.id}/{f} ({e.type}) = {val}")
    return "\n".join(lines)
CUR_TURN, CUR_SUMMARY = ex.TURN_RULES, ex._record_summary

d = tempfile.mkdtemp()
c = TestClient(create_app(Settings(database_url=f"sqlite:///{d}/t.db", data_dir=d, static_dir=d, demo_seed=False, gemma_enabled=True,
                                   extraction_provider="ollama", ollama_url="http://127.0.0.1:11434", gemma_timeout_s=90)))
extractor = ex.OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
states = []
for _ in range(5):
    body = c.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1",
                  "transcript": "आज सीतापुर में आठ घर गई। गीता की बेटी को दो दिन से दस्त है, सी एच सी भेजा।"}).json()
    while body["next"]["kind"] in ("ask", "repeat"):
        path = body["next"]["path"]
        body = c.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "transcript": {"age_years": "सात साल"}[path.split("/")[-1]],
                      "expecting": {"kind": "answer", "path": path, "attempt": 0}}).json()
    v = Visit(**body["visit"]); v.transcript.append("नहीं, घर नौ थे")
    states.append((v, {"kind": "confirm", "attempt": 0, "readback": body["next"]["readback_token"]}))
for label, turn, summary in (("committed", HEAD_TURN, head_summary), ("current", CUR_TURN, CUR_SUMMARY)):
    ex.TURN_RULES, ex._record_summary = turn, summary
    out = []
    for v, exp in states:
        r = asyncio.run(extractor.interpret(v, "नहीं, घर नौ थे", exp, load_pack("hi")))
        out.append([(o.path.split("/")[-1], o.value) for o in r.ops if o.path.split("/")[-1] in ("households_visited", "count")] or r.intent)
    print(label, out, flush=True)
