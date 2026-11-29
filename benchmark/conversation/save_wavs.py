import sys, tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
out = Path(sys.argv[1])
d = tempfile.mkdtemp()
c = TestClient(create_app(Settings(database_url=f"sqlite:///{d}/w.db", data_dir=d, static_dir=d, demo_seed=False, gemma_enabled=False,
                                   asr_url="http://127.0.0.1:8765", tts_url="http://127.0.0.1:8766")))
LINES = {"en": ["Rahul.", "Three days.", "Yes.", "P H C.", "Thirty years.", "Sorry, I meant Rohit.", "No.", "My mother Sita."]}
for lang, lines in LINES.items():
    for i, text in enumerate(lines):
        url = c.post("/api/speech/prepare", json={"lang": lang, "text": text}).json()["audio_url"]
        (out / f"{lang}_{i}.wav").write_bytes(c.get(url).content)
        (out / f"{lang}_{i}.txt").write_text(text)
print("saved", len(list(out.glob("*.wav"))))
