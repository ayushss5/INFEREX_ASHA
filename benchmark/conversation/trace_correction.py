"""Trace the Hindi read-back correction with real Gemma: the state before it, the exact prompt sent, Gemma's raw reply,
the parsed intent and ops, every validation check per op, and why the app ended where it did. Fresh visit per run."""
import json, sys, tempfile
import httpx
from fastapi.testclient import TestClient
import app.api.voice as voice
from app.config import Settings
from app.lang.normalize import contains, normalize
from app.lang.packs import load_pack
from app.main import create_app
from app.providers.extract_ollama import OllamaExtractor
from app.schemas import NUMERIC_FIELDS, Visit

CORRECTION = "नहीं, घर नौ थे"
exchanges = []

class Recording(httpx.AsyncHTTPTransport):
    async def handle_async_request(self, request):
        response = await super().handle_async_request(request)
        if request.url.path == "/api/chat":
            await response.aread()
            exchanges.append((json.loads(request.content), json.loads(response.content)))
        return response

d = tempfile.mkdtemp()
c = TestClient(create_app(Settings(database_url=f"sqlite:///{d}/t.db", data_dir=d, static_dir=d, demo_seed=False, gemma_enabled=True,
                                   extraction_provider="ollama", ollama_url="http://127.0.0.1:11434", gemma_timeout_s=90)))
c.app.state.providers.extraction_live = OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest", transport=Recording())
pack = load_pack("hi")
for run in range(int(sys.argv[1])):
    body = c.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1",
                  "transcript": "आज सीतापुर में आठ घर गई। गीता की बेटी को दो दिन से दस्त है, सी एच सी भेजा।"}).json()
    while body["next"]["kind"] in ("ask", "repeat"):
        path = body["next"]["path"]
        body = c.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "transcript": "सात साल",
                      "expecting": {"kind": "answer", "path": path, "attempt": 0}}).json()
    state = Visit(**body["visit"])
    exchanges.clear()
    exp = {"kind": "confirm", "attempt": 0, "readback": body["next"]["readback_token"]}
    r = c.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "transcript": CORRECTION, "expecting": exp}).json()
    print(f"\n=== run {run} ===\nREAD-BACK: {body['next']['text']}\nCORRECTION: {CORRECTION}")
    if not exchanges:
        print("no model call:", r["provider"]); continue
    request, response = exchanges[-1]
    if run == 0:
        print("PROMPT (system):\n" + request["messages"][0]["content"] + "\nPROMPT (user): " + request["messages"][1]["content"])
    raw = response["message"]["content"]
    print("RAW GEMMA:", raw)
    draft = json.loads(raw)
    keywords = {normalize(k, pack): f for k, f in pack.lexicon.field_keywords.items()}
    named = {keywords[t] for t in normalize(CORRECTION, pack).split() if t in keywords} & NUMERIC_FIELDS
    state.transcript.append(CORRECTION)
    for op in draft["ops"]:
        field = op["path"].split("/")[-1]
        po = voice.PatchOp(op="set", path=op["path"], value=op["value"], evidence=op["evidence"] or None)
        print(f"  op {field}={op['value']!r} ev={op['evidence']!r}: evidence in reply={contains(CORRECTION, op['evidence'] or '', pack) if op['evidence'] else False}"
              f" restates current={voice._restated(state, po, CORRECTION, pack)} numeric field her words name={sorted(named)}")
    print(f"APP: intent={r['intent']} houses={r['visit']['households_visited']['value']} next={r['next']['kind']}: {r['next']['text'][:60]}")
