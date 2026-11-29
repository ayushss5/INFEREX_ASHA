import tempfile, json
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
d = tempfile.mkdtemp()
c = TestClient(create_app(Settings(database_url=f"sqlite:///{d}/p.db", data_dir=d, static_dir=d, demo_seed=False, gemma_enabled=False,
                                   asr_url="http://127.0.0.1:8765", tts_url="http://127.0.0.1:8766")))
for text in ["Today I visited one house in Rampur. Someone in the house has a fever.",
             "Today I visited one house in Rampur. Someone in the house is unwell with fever.",
             "Today I visited one house in Rampur. Someone in the house has a high temperature and fever."]:
    url = c.post("/api/speech/prepare", json={"lang": "en", "text": text}).json()["audio_url"]
    r = c.post("/api/transcribe", data={"lang": "en"}, files={"audio": ("a.wav", c.get(url).content, "audio/wav")}).json()
    print(json.dumps({"said": text[38:], "heard": r["transcript"], "review": r.get("review")}))
