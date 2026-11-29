"""Time a whole visit per language through the real app: TTS synthesis, ASR transcription and the visit turn for every
spoken line, with which component decided each turn. Real Gemma, ASR and TTS; disposable SQLite. Prints a summary.

Run from backend/:  PYTHONPATH=. .venv/bin/python -W ignore ../benchmark/conversation/latency_flow.py <rounds>
"""
import statistics, sys, tempfile, time
from collections import defaultdict
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app

LINES = {   # the lines the audio end-to-end found intelligible (e2e_audio.py)
    "hi": ["आज रामपुर में एक घर गई। घर में किसी को बुखार है।", {"person_name": "राहुल।", "duration_days": "तीन दिन से।",
           "referred": "हाँ", "referred_to": "पी एच सी", "age_years": "तीस साल।"}, "हाँ"],
    "bn": ["আজ সোনারপুরে একটা বাড়ি গেলাম। বাড়িতে একজনের জ্বর হয়েছে।", {"person_name": "রাহুল।", "duration_days": "তিন দিন ধরে।",
           "referred": "না, রেফার করিনি।", "age_years": "ত্রিশ বছর।"}, "হ্যাঁ"],
    "en": ["Today I visited one house in Rampur. Someone in the house has a fever.", {"person_name": "The patient's name is Rahul.",
           "duration_days": "He has been unwell for three days.", "referred": "Yes, I referred him.",
           "referred_to": "I referred him to the CHC.", "age_years": "He is thirty years old."}, "Yes, that is correct."],
}
d = tempfile.mkdtemp()
c = TestClient(create_app(Settings(database_url=f"sqlite:///{d}/l.db", data_dir=d, static_dir=d, demo_seed=False, gemma_enabled=True,
                                   extraction_provider="ollama", ollama_url="http://127.0.0.1:11434", gemma_timeout_s=90,
                                   asr_url="http://127.0.0.1:8765", tts_url="http://127.0.0.1:8766")))
times = defaultdict(list)

def timed(key, fn):
    at = time.perf_counter(); out = fn(); times[key].append((time.perf_counter() - at) * 1000); return out

def spoken(lang, text, typed_report=False):
    url = timed("tts_prepare+synth", lambda: (lambda u: (u, c.get(u).content))(c.post("/api/speech/prepare", json={"lang": lang, "text": text}).json()["audio_url"]))[1]
    heard = timed(f"asr_{lang}", lambda: c.post("/api/transcribe", data={"lang": lang}, files={"audio": ("a.wav", url, "audio/wav")}).json())
    return (text, "typed") if heard.get("review") else (heard["transcript"], "live")

for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 2):
    for lang, (report, answers, yes) in LINES.items():
        text, source = spoken(lang, report)
        body = timed("extract (Gemma)", lambda: c.post("/api/visit/start", json={"lang": lang, "worker_id": "demo-asha-1", "transcript": text, "source": source}).json())
        start = time.perf_counter()
        while body["next"]["kind"] in ("ask", "repeat", "readback"):
            n = body["next"]
            line = yes if n["kind"] == "readback" else answers[n["path"].split("/")[-1]]
            exp = ({"kind": "confirm", "attempt": 0, "readback": n["readback_token"]} if n["kind"] == "readback"
                   else {"kind": "answer", "path": n["path"], "attempt": 0 if n["kind"] == "ask" else 1})
            text, source = spoken(lang, line)
            at = time.perf_counter()
            body = c.post("/api/visit/turn", json={"lang": lang, "visit": body["visit"], "transcript": text, "source": source, "expecting": exp}).json()
            times[f"turn: {body['provider']['extraction']}"].append((time.perf_counter() - at) * 1000)
        assert body["next"]["kind"] == "ready_to_save", body["next"]
        times[f"whole visit after the report ({lang})"].append((time.perf_counter() - start) * 1000)

for key in sorted(times):
    v = times[key]
    print(f"{key:44s} n={len(v):3d}  median {statistics.median(v):8.0f} ms  max {max(v):8.0f} ms")
