"""Reproduce conversation failures with REAL Gemma through the app API (throwaway SQLite). Prints each turn."""
import json, sys, tempfile
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app

d = tempfile.mkdtemp()
c = TestClient(create_app(Settings(database_url=f"sqlite:///{d}/r.db", data_dir=d, gemma_enabled=True, extraction_provider="ollama",
                                   ollama_url="http://127.0.0.1:11434", gemma_timeout_s=90, demo_seed=False, static_dir=d)))
wid = {"en": "demo-asha-1", "hi": "demo-asha-1", "bn": "demo-asha-3"}

def entry_view(v):
    out = []
    for e in v["entries"]:
        out.append({"type": e["type"], **{k: f"{e[k]['value']}[{e[k]['status'][0]}]" for k in e
                    if isinstance(e[k], dict) and (e[k]["value"] is not None or k in ("person_name", "relation"))}})
    return out

def run(lang, report, replies):
    b = c.post("/api/visit/start", json={"lang": lang, "worker_id": wid[lang], "transcript": report, "source": "typed"}).json()
    print(f"\n### [{lang}] REPORT: {report}")
    print("   record:", json.dumps(entry_view(b["visit"]), ensure_ascii=False))
    for reply in replies:
        n = b["next"]
        print(f"   APP  ({n['kind']}, {(n.get('path') or '').split('/')[-1]}): {n['text']}")
        if n["kind"] == "ready_to_save":
            break
        if n["kind"] == "readback":
            exp = {"kind": "confirm", "attempt": 0, "readback": n["readback_token"]}
        else:
            exp = {"kind": "answer", "path": n["path"], "attempt": 0 if n["kind"] == "ask" else 1} if n.get("path") else {"kind": "confirm", "attempt": 0}
        r = c.post("/api/visit/turn", json={"lang": lang, "visit": b["visit"], "transcript": reply, "source": "typed", "expecting": exp})
        if r.status_code != 200:
            print("   HTTP", r.status_code, r.text[:200]); return
        b = r.json()
        print(f"   WORKER: {reply}   -> intent={b.get('intent')} by={b['provider']['extraction']}")
        print("   record:", json.dumps(entry_view(b["visit"]), ensure_ascii=False))
    print(f"   APP  ({b['next']['kind']}): {b['next']['text']}")

scenarios = json.load(open(sys.argv[1]))
for s in scenarios:
    run(s["lang"], s["report"], s["replies"])
