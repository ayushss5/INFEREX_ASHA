import json, tempfile
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
d = tempfile.mkdtemp()
c = TestClient(create_app(Settings(database_url=f"sqlite:///{d}/p.db", data_dir=d, static_dir=d, demo_seed=False, gemma_enabled=False,
                                   asr_url="http://127.0.0.1:8765", tts_url="http://127.0.0.1:8766")))
LINES = [("bn", "দুঃখিত, নাম সুমন।"), ("bn", "দুঃখিত, নাম অমিত।"), ("bn", "দুঃখিত, ওর নাম সুমন।"), ("bn", "না, নাম সুমন।")]
for lang, text in LINES:
    url = c.post("/api/speech/prepare", json={"lang": lang, "text": text}).json()["audio_url"]
    r = c.post("/api/transcribe", data={"lang": lang}, files={"audio": ("a.wav", c.get(url).content, "audio/wav")})
    j = r.json() if r.status_code == 200 else {"transcript": f"HTTP {r.status_code}: {r.json().get('detail')}"}
    print(json.dumps({"lang": lang, "said": text, "heard": j["transcript"], "review": j.get("review")}, ensure_ascii=False), flush=True)
