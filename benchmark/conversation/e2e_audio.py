"""End-to-end, through the real app: every worker line is SPOKEN (the app's own Indic-TTS voice), TRANSCRIBED by the real
ASR sidecar, and the transcript drives the visit with real Gemma 4. Then confirm, save, save again (must not duplicate),
reopen through the API, and read the rows straight from the disposable SQLite file.

Run from backend/:  PYTHONPATH=. .venv/bin/python -W ignore <this file> <scratch dir>
Fictional people and places only.
"""
import json
import sqlite3
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
DB = OUT / "e2e.db"
if DB.exists():
    DB.unlink()
settings = Settings(database_url=f"sqlite:///{DB}", data_dir=str(OUT), static_dir=str(OUT), demo_seed=False,
                    gemma_enabled=True, extraction_provider="ollama", ollama_url="http://127.0.0.1:11434",
                    gemma_timeout_s=90, asr_url="http://127.0.0.1:8765", tts_url="http://127.0.0.1:8766")

# what the worker says, by the field the app asks about; the report starts the visit
# Lines chosen so the app's synthetic voice is intelligible to the recognisers (29 Nov 2026 check): one-word English
# replies, English symptom words and some names were misheard ("fever" -> "favor", "Rahul." -> "Not good."), so the
# English answers are full sentences; the English report is typed when the app flags it for review.
SCRIPT = {
    "en": {"report": "Today I visited one house in Rampur. Someone in the house has a fever.",
           "person_name": "The patient's name is Rahul.", "duration_days": "He has been unwell for three days.",
           "referred": "Yes, I referred him.", "referred_to": "I referred him to the CHC.",
           "age_years": "He is thirty years old.", "correction": "Sorry, the name is Mohan.", "confirm": "Yes, that is correct.",
           "expect": {"person_name": "Mohan", "relation": "self", "duration_days": 3, "referred": "yes",
                      "referred_to": "CHC", "age_years": 30}},
    "hi": {"report": "आज रामपुर में एक घर गई। घर में किसी को बुखार है।",
           "person_name": "राहुल।", "duration_days": "तीन दिन से।", "referred": "हाँ", "referred_to": "पी एच सी",
           "age_years": "तीस साल।", "correction": "माफ़ कीजिए, नाम रोहित है।", "confirm": "हाँ",
           "expect": {"person_name": "रोहित", "relation": "self", "duration_days": 3, "referred": "yes",
                      "referred_to": "PHC", "age_years": 30}},
    "bn": {"report": "আজ সোনারপুরে একটা বাড়ি গেলাম। বাড়িতে একজনের জ্বর হয়েছে।",
           "person_name": "রাহুল।", "duration_days": "তিন দিন ধরে।", "referred": "না, রেফার করিনি।", "referred_to": "-",
           "age_years": "ত্রিশ বছর।", "correction": "দুঃখিত, নাম সুমন।", "confirm": "হ্যাঁ",
           "expect": {"person_name": "সুমন", "relation": "self", "duration_days": 3, "referred": "no",
                      "referred_to": "No referral", "age_years": 30}},
}

log = []


def note(*parts):
    line = " ".join(str(p) for p in parts)
    log.append(line)
    print(line, flush=True)


def speak_and_hear(c, lang, text):
    """The app's TTS speaks the line; the app's /api/transcribe hears it. Returns (utterance, source): what the ASR heard,
    or, when the app flags the transcript for review (the screen asks her to check it), the line as she would type it."""
    url = c.post("/api/speech/prepare", json={"lang": lang, "text": text}).json()["audio_url"]
    assert url, f"no speech for {text!r}"
    wav = c.get(url).content
    assert wav[:4] == b"RIFF", "speech output is not WAV"
    r = c.post("/api/transcribe", data={"lang": lang}, files={"audio": ("line.wav", wav, "audio/wav")})
    assert r.status_code == 200, r.text
    heard = r.json()
    if heard.get("review"):
        note(f"  ASR heard {heard['transcript']!r}; flagged for review {heard['review']}: typed instead")
        return text, "typed"
    return heard["transcript"], "live"


def entry_values(e):
    return {k: e[k]["value"] for k in ("person_name", "relation", "patient_name", "symptoms", "duration_days", "referred",
                                       "referred_to", "age_years")}


with TestClient(create_app(settings)) as c:
    assert c.get("/api/health/extraction").json()["live"]
    worker = c.post("/api/workers", json={"display_name": "Fictional E2E worker", "village": "Rampur", "language": "en"}).json()["id"]
    summary = {}
    for lang, script in SCRIPT.items():
        note(f"\n===== {lang} =====")
        heard, source = speak_and_hear(c, lang, script["report"])
        note(f"SAID : {script['report']}\nUSED : {heard} ({source})")
        t0 = time.perf_counter()
        body = c.post("/api/visit/start", json={"lang": lang, "worker_id": worker, "transcript": heard, "source": source}).json()
        if not body["visit"]["entries"]:
            note("  no entry extracted:", body["next"]["text"])
            summary[lang] = {"error": "no entry extracted", "heard": heard}
            continue
        note(f"  extract by {body['provider']['extraction']} in {time.perf_counter() - t0:.1f}s:",
             json.dumps(entry_values(body["visit"]["entries"][0]), ensure_ascii=False))
        corrected = False
        for _ in range(12):
            n = body["next"]
            note(f"APP ({n['kind']}, {(n.get('path') or '').split('/')[-1]}): {n['text']}")
            if n["kind"] == "ready_to_save":
                break
            if n["kind"] == "readback":
                line = script["confirm"] if corrected else script["correction"]
                corrected = True
                expecting = {"kind": "confirm", "attempt": 0, "readback": n["readback_token"]}
            elif n["kind"] in ("ask", "repeat"):
                line = script[n["path"].split("/")[-1]]
                expecting = {"kind": "answer", "path": n["path"], "attempt": 0 if n["kind"] == "ask" else 1}
            else:
                note("  stopped: the app showed", n["kind"])
                break
            heard, source = speak_and_hear(c, lang, line)
            body = c.post("/api/visit/turn", json={"lang": lang, "visit": body["visit"], "transcript": heard,
                                                   "source": source, "expecting": expecting}).json()
            note(f"  SAID: {line} | HEARD: {heard} | intent={body.get('intent')} by={body['provider']['extraction']}")
        visit = body["visit"]
        values = entry_values(visit["entries"][0])
        ready = body["next"]["kind"] == "ready_to_save"
        first = c.put(f"/api/visits/{visit['id']}", json=visit).json() if ready else None
        second = c.put(f"/api/visits/{visit['id']}", json=visit).json() if ready else None
        reopened = [v for v in c.get(f"/api/visits?worker_id={worker}").json() if v["visit"]["id"] == visit["id"]]
        stored = entry_values(reopened[0]["visit"]["entries"][0]) if reopened else None
        summary[lang] = {"visit_id": visit["id"], "ready_to_save": ready, "first_save_created": first and first["created"],
                         "second_save_created": second and second["created"], "reopened": len(reopened),
                         "stored": stored, "expected": script["expect"],
                         "matches": stored is not None and all(stored[k] == v for k, v in script["expect"].items())}
        note("RESULT:", json.dumps(summary[lang], ensure_ascii=False))

# straight from the database file, not through the app
con = sqlite3.connect(DB)
rows = con.execute("SELECT id, language, is_complete, payload FROM visits ORDER BY created_at").fetchall()
entry_rows = con.execute("SELECT visit_id, person_name, relation, duration_days, referred_to, age_years FROM visit_entries").fetchall()
note(f"\nDB visits rows: {len(rows)}; visit_entries rows: {len(entry_rows)}")
for vid, language, complete, payload in rows:
    village = json.loads(payload)["village"]["value"]
    e = json.loads(payload)["entries"][0]
    note(f"  visits {language} village={village!r}")
    note(f"  visits {language} complete={complete} payload: person_name={e['person_name']['value']!r} relation={e['relation']['value']!r}"
         f" duration_days={e['duration_days']['value']!r} referred={e['referred']['value']!r} referred_to={e['referred_to']['value']!r}"
         f" age={e['age_years']['value']!r}")
for row in entry_rows:
    note("  visit_entries:", row)
(OUT / "e2e_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
(OUT / "e2e_log.txt").write_text("\n".join(log))
