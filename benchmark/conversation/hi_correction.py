"""Reach the Hindi read-back with real Gemma, then send the correction "नहीं, घर नौ थे" 5 times from that same state,
printing Gemma's raw turn output and what the app did with it."""
import asyncio, json, sys, tempfile
from fastapi.testclient import TestClient
from app.config import Settings
from app.lang.packs import load_pack
from app.main import create_app
from app.providers.extract_ollama import OllamaExtractor
from app.schemas import Visit

d = tempfile.mkdtemp()
c = TestClient(create_app(Settings(database_url=f"sqlite:///{d}/h.db", data_dir=d, static_dir=d, demo_seed=False,
                                   gemma_enabled=True, extraction_provider="ollama", ollama_url="http://127.0.0.1:11434",
                                   gemma_timeout_s=90)))
ex = OllamaExtractor("http://127.0.0.1:11434", "gemma4:latest")
for run in range(int(sys.argv[1]) if len(sys.argv) > 1 else 4):
    body = c.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1",
                  "transcript": "आज सीतापुर में आठ घर गई। गीता की बेटी को दो दिन से दस्त है, सी एच सी भेजा।"}).json()
    answers = {"age_years": "सात साल", "households_visited": "आठ घर", "village": "सीतापुर"}
    while body["next"]["kind"] in ("ask", "repeat"):
        path = body["next"]["path"]
        body = c.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "transcript": answers[path.split("/")[-1]],
                      "expecting": {"kind": "answer", "path": path, "attempt": 0}}).json()
    exp = {"kind": "confirm", "attempt": 0, "readback": body["next"]["readback_token"]}
    visit = Visit(**body["visit"])
    visit.transcript.append("नहीं, घर नौ थे")
    raw = asyncio.run(ex.interpret(visit, "नहीं, घर नौ थे", exp, load_pack("hi")))
    r = c.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "transcript": "नहीं, घर नौ थे", "expecting": exp}).json()
    print(run, "gemma:", raw.intent, [(o.path.split("/")[-1], o.value, o.evidence) for o in raw.ops], "| app:", r["intent"],
          r["visit"]["households_visited"]["value"], flush=True)
