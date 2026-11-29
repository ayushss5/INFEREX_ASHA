"""Reproduce defect 1 (read-back confirmation) and defect 2 (illness duration) through the real app API.

Throwaway SQLite; no ASR or TTS. Mode "rules" is the credential-free Docker path (no Gemma). Mode "gemma" uses real
Gemma 4 on the local Ollama. The API is stateless (the client sends the visit), so every phrase is tried from the same
conversation state and each trial is independent. `expecting` is built exactly as frontend/src/lib/conversation.ts does.

All names and places are fictional. Run from backend/:
    PYTHONPATH=. .venv/bin/python ../benchmark/voice_repair/repro.py rules|gemma [label]
"""

import json
import sys
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.engine.answers import duration_answer
from app.lang.packs import load_pack
from app.lang.yesno import classify_short
from app.main import create_app

MODE = sys.argv[1] if len(sys.argv) > 1 else "rules"
LABEL = sys.argv[2] if len(sys.argv) > 2 else "before"
OUT = Path(__file__).parent / "results"
OUT.mkdir(exist_ok=True)

tmp = tempfile.mkdtemp()
settings = dict(database_url=f"sqlite:///{tmp}/r.db", data_dir=tmp, demo_seed=False, static_dir=tmp, asr_url=None, tts_url=None)
if MODE == "gemma":
    settings.update(gemma_enabled=True, extraction_provider="ollama", ollama_url="http://127.0.0.1:11434", gemma_timeout_s=90)
else:
    settings.update(gemma_enabled=False, extraction_provider="rules")
client = TestClient(create_app(Settings(**settings)))
WORKER = {"en": "demo-asha-1", "hi": "demo-asha-1", "bn": "demo-asha-3"}

# Canned answers to drive a visit to the question under test. Fictional.
CANNED = {
    "en": {"village": "Rampur.", "households_visited": "Five houses.", "person_name": "Ramesh ji.", "relation": "His son.",
           "symptoms": "Fever.", "duration_days": "Three days.", "referred": "Yes.", "referred_to": "PHC.",
           "age_years": "30 years."},
    "hi": {"village": "रामपुर।", "households_visited": "पाँच घर।", "person_name": "रमेश जी।", "relation": "उनका बेटा।",
           "symptoms": "बुखार।", "duration_days": "तीन दिन से।", "referred": "हाँ।", "referred_to": "पी एच सी।",
           "age_years": "30 साल।"},
    "bn": {"village": "রামপুর।", "households_visited": "পাঁচটা বাড়ি।", "person_name": "রমেশ।", "relation": "ওঁর ছেলে।",
           "symptoms": "জ্বর।", "duration_days": "তিন দিন ধরে।", "referred": "হ্যাঁ।", "referred_to": "পি এইচ সি।",
           "age_years": "30 বছর।"},
}
# Reports in the pattern both the rule extractor (languages/*/rules.json) and Gemma read: "X's son has a fever".
# FULL states every fact, so the next step is the read-back (or the age question in rules mode); NO_DURATION omits it.
FULL = {
    "en": "Today I visited 5 houses in Rampur. Ramesh ji's son has had a fever for 3 days. He is 30 years old. I referred him to the PHC.",
    "hi": "आज मैंने रामपुर में 5 घर देखे। रमेश जी के बेटे को 3 दिन से बुखार है। उसकी उम्र 30 साल है। उसे PHC भेजा।",
    "bn": "আজ রামপুরে 5 বাড়ি গেছি। রমেশের ছেলের 3 দিন ধরে জ্বর। ওর বয়স 30 বছর। ওকে PHC তে পাঠিয়েছি।",
}
NO_DURATION = {
    "en": "Today I visited 5 houses in Rampur. Ramesh ji's son has a fever. He is 30 years old. I referred him to the PHC.",
    "hi": "आज मैंने रामपुर में 5 घर देखे। रमेश जी के बेटे को बुखार है। उसकी उम्र 30 साल है। उसे PHC भेजा।",
    "bn": "আজ রামপুরে 5 বাড়ি গেছি। রমেশের ছেলের জ্বর। ওর বয়স 30 বছর। ওকে PHC তে পাঠিয়েছি।",
}

# The task's phrases. expected: confirm = may save; deny = must ask what to change; not_confirm = anything but a save.
CONFIRM = {
    "en": [
        *[(p, "confirm") for p in ["Yes.", "Yes, it is correct.", "Yes, everything is correct.", "Yes, that's right.",
                                   "Yes, all correct.", "Everything is correct.", "That's correct.",
                                   "All the information is correct.", "Yes, you got it right.", "Yes, please save it."]],
        *[(p, "deny") for p in ["No.", "No, it is incorrect.", "No, that's not right.", "Something is wrong.",
                                "No, not everything is correct.", "There is a mistake.", "Not correct."]],
        *[(p, "not_confirm") for p in ["Yes, but the age is wrong.", "Yes, except the number of houses.",
                                       "No, actually everything except the name is correct.", "Maybe everything is correct.",
                                       "I think so.", "I am not sure.", "Did I say yes?"]],
    ],
    "hi": [
        *[(p, "confirm") for p in ["हाँ।", "हाँ, सही है।", "हाँ, सब सही है।", "बिल्कुल सही है।", "जी हाँ, सही है।",
                                   "हाँ, सारी जानकारी सही है।", "हाँ, इसे सेव कर दीजिए।", "हाँ, everything correct है।",
                                   "Yes, सब सही है।"]],
        *[(p, "deny") for p in ["नहीं।", "नहीं, सही नहीं है।", "नहीं, कुछ गलत है।", "सारी जानकारी सही नहीं है।", "इसमें गलती है।"]],
        *[(p, "not_confirm") for p in ["हाँ, लेकिन उम्र गलत है।"]],
    ],
    "bn": [
        *[(p, "confirm") for p in ["হ্যাঁ।", "হ্যাঁ, ঠিক আছে।", "হ্যাঁ, সব ঠিক আছে।", "একদম ঠিক আছে।", "হ্যাঁ, সব তথ্য ঠিক আছে।",
                                   "হ্যাঁ, সেভ করে দিন।", "হ্যাঁ, সব correct আছে।", "Yes, সব ঠিক আছে।",
                                   "হ্যাঁ সব ঠিক আছে"]],          # the last: the manual test's transcript, as ASR gave it
        *[(p, "deny") for p in ["না।", "না, ঠিক নেই।", "কিছু ভুল আছে।", "না, সব ঠিক নেই।", "এখানে ভুল আছে।"]],
        *[(p, "not_confirm") for p in ["হ্যাঁ, কিন্তু নামটা ভুল।"]],
    ],
}
# The task's duration phrases, with what a correct reading must keep (None: must not be stored as an exact value).
DURATION = {
    "en": [("Three days.", "3 days"), ("Since yesterday.", "1 day"), ("Since this morning.", "under a day"),
           ("Twelve hours.", "12 hours"), ("One week.", "1 week"), ("Two weeks.", "2 weeks"), ("One month.", "1 month"),
           ("Two months.", "2 months"), ("Six months.", "6 months"), ("One year.", "1 year"), ("Two years.", "2 years"),
           ("One and a half months.", "1.5 months"), ("Two months and three days.", "2 months 3 days"),
           ("3 days", "3 days"), ("A few days.", None), ("Two or three weeks.", None), ("Maybe one month.", None),
           ("Around six months.", None), ("A long time.", None), ("I don't remember.", None)],
    "hi": [("तीन दिन से।", "3 days"), ("कल से।", "1 day"), ("आज सुबह से।", "under a day"), ("बारह घंटे से।", "12 hours"),
           ("एक हफ्ते से।", "1 week"), ("दो सप्ताह से।", "2 weeks"), ("एक महीने से।", "1 month"), ("छह महीने से।", "6 months"),
           ("एक साल से।", "1 year"), ("डेढ़ महीने से।", "1.5 months"), ("ढाई साल से।", "2.5 years"), ("३ दिन से।", "3 days"),
           ("2 months से", "2 months"), ("दो-तीन हफ्ते से।", None), ("शायद एक महीने से।", None), ("बहुत दिनों से।", None),
           ("याद नहीं।", None)],
    "bn": [("তিন দিন ধরে।", "3 days"), ("গতকাল থেকে।", "1 day"), ("আজ সকাল থেকে।", "under a day"),
           ("বারো ঘণ্টা ধরে।", "12 hours"), ("এক সপ্তাহ ধরে।", "1 week"), ("দুই সপ্তাহ ধরে।", "2 weeks"),
           ("এক মাস ধরে।", "1 month"), ("ছয় মাস ধরে।", "6 months"), ("এক বছর ধরে।", "1 year"), ("দেড় মাস ধরে।", "1.5 months"),
           ("আড়াই বছর ধরে।", "2.5 years"), ("৩ দিন ধরে।", "3 days"), ("পাঁচ মাস", "5 months"), ("ফাইভ মান্থস", "5 months"),
           ("2 months ধরে", "2 months"), ("দুই তিন সপ্তাহ ধরে।", None), ("মনে নেই।", None)],
}


def expecting_for(nxt: dict, prev: dict | None) -> dict | None:
    """frontend/src/lib/conversation.ts expectingFor()"""
    kind = nxt["kind"]
    if kind == "ask":
        return {"kind": "answer", "path": nxt["path"], "attempt": 0}
    if kind == "identity_check":
        return {"kind": "identity", "path": nxt["path"], "candidate": nxt["candidate"]}
    if kind == "readback":
        return {"kind": "confirm", "attempt": 0, "readback": nxt.get("readback_token")}
    if kind == "ask_correction":
        return {"kind": "correction"}
    if kind in ("repeat", "picker"):
        if prev and prev["kind"] == "identity" and nxt.get("path"):
            return {"kind": "answer", "path": nxt["path"], "attempt": 2}
        if not prev:
            return {"kind": "answer", "path": nxt["path"], "attempt": 1} if nxt.get("path") else {"kind": "confirm", "attempt": 1}
        return {**prev, "attempt": prev.get("attempt", 0) + 1}
    return prev


def turn(lang, visit, expecting, transcript):
    r = client.post("/api/visit/turn", json={"lang": lang, "worker_id": WORKER[lang], "visit": visit, "transcript": transcript,
                                              "source": "typed", "expecting": expecting})
    assert r.status_code == 200, (r.status_code, r.text[:300])
    return r.json()


def drive(lang: str, report: str, stop: str):
    """Answer the app's questions with canned replies until `stop` ("readback" or "duration") is reached."""
    reply = client.post("/api/visit/start", json={"lang": lang, "worker_id": WORKER[lang], "transcript": report,
                                                   "source": "typed"}).json()
    exp, path = None, []
    for _ in range(20):
        nxt = reply["next"]
        exp = expecting_for(nxt, exp)
        field = (nxt.get("path") or "").split("/")[-1]
        if stop == "readback" and nxt["kind"] == "readback" or stop == "duration" and nxt["kind"] == "ask" and field == "duration_days":
            return reply, exp, path
        if nxt["kind"] in ("ask", "repeat") and field:
            path.append(f"{nxt['kind']}:{field}")
            reply = turn(lang, reply["visit"], exp, CANNED[lang][field])
        elif nxt["kind"] == "identity_check":
            path.append("identity_check")
            reply = turn(lang, reply["visit"], exp, CANNED[lang]["referred"])   # a plain yes
        else:
            raise RuntimeError(f"cannot drive {lang} past {nxt['kind']}: {nxt['text']}")
    raise RuntimeError("no stop reached")


def entry(visit):
    return next(e for e in visit["entries"] if e["type"] == "sick_referral")


def main():
    started = time.time()
    rows = {"mode": MODE, "label": LABEL, "confirm": [], "duration": [], "classifier": {}}
    for lang in ("en", "hi", "bn"):
        pack = load_pack(lang)
        rows["classifier"][lang] = {p: classify_short(p, pack) for p, _ in CONFIRM[lang]}
        rows["classifier"][lang + "_duration"] = {p: duration_answer(p, pack) for p, _ in DURATION[lang]}
        state, exp, path = drive(lang, FULL[lang], "readback")
        print(f"\n## [{lang}] read-back reached after {path or 'the report'}: {state['next']['text']}")
        for phrase, expected in CONFIRM[lang]:
            out = turn(lang, state["visit"], exp, phrase)
            nxt = out["next"]
            ok = {"confirm": nxt["kind"] == "ready_to_save",
                  "deny": nxt["kind"] == "ask_correction",
                  "not_confirm": nxt["kind"] != "ready_to_save"}[expected]
            rows["confirm"].append({"lang": lang, "phrase": phrase, "expected": expected, "classify_short": classify_short(phrase, pack),
                                    "intent": out["intent"], "provider": out["provider"]["extraction"], "next": nxt["kind"],
                                    "text": nxt["text"], "ok": ok})
            print(f"  {'PASS' if ok else 'FAIL'}  {phrase!r:48} expected={expected:11} intent={out['intent']:9} "
                  f"by={out['provider']['extraction']:24} next={nxt['kind']}: {nxt['text'][:70]}")
        state, exp, path = drive(lang, NO_DURATION[lang], "duration")
        print(f"\n## [{lang}] duration question after {path or 'the report'}: {state['next']['text']}")
        for phrase, meaning in DURATION[lang]:
            out = turn(lang, state["visit"], exp, phrase)
            d = entry(out["visit"])["duration_days"]
            nxt = out["next"]
            rows["duration"].append({"lang": lang, "phrase": phrase, "meaning": meaning, "duration_answer": duration_answer(phrase, pack),
                                     "intent": out["intent"], "provider": out["provider"]["extraction"], "value": d["value"],
                                     "status": d["status"], "next": nxt["kind"], "text": nxt["text"]})
            print(f"  {phrase!r:34} means={str(meaning):16} -> duration_days={d['value']!s:6} [{d['status']:11}] "
                  f"intent={out['intent']:9} by={out['provider']['extraction']:22} next={nxt['kind']}: {nxt['text'][:60]}")
    rows["seconds"] = round(time.time() - started, 1)
    target = OUT / f"repro_{LABEL}_{MODE}.json"
    target.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    passed = sum(r["ok"] for r in rows["confirm"])
    print(f"\nconfirmation: {passed}/{len(rows['confirm'])} as expected; {rows['seconds']} s; wrote {target}")


if __name__ == "__main__":
    main()
