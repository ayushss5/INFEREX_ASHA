"""Credential-free container check of the repaired behaviours, over HTTP only (standard library, fictional data).

For each language: a typed report → the duration in her own unit → the remaining questions → the read-back says the
duration in that unit → a natural "yes" confirms → saved once (a replay creates nothing) → the export carries the
duration. Also: "There is a mistake." asks what to change and writes nothing, and a natural yes to a read-back made
stale by a correction confirms nothing.
Usage: python3 benchmark/voice_repair/docker_smoke.py http://127.0.0.1:18080
"""

import json
import sys
import urllib.request

BASE = sys.argv[1].rstrip("/")


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if r.headers.get_content_type() == "application/json" else raw.decode("utf-8")


def turn(lang, reply, text, expecting):
    return call("POST", "/api/visit/turn", {"lang": lang, "worker_id": WORKER[lang], "visit": reply["visit"],
                                            "transcript": text, "source": "typed", "expecting": expecting})


WORKER = {"en": "demo-asha-1", "hi": "demo-asha-1", "bn": "demo-asha-3"}
CASES = {
    "en": ("Today I visited 5 houses in Rampur. Ramesh ji's son has a fever. I referred him to the PHC.",
           {"duration_days": "Two months.", "referred": "Yes, to the PHC.", "referred_to": "PHC.", "age_years": "30 years."},
           " for 2 months", "Yes, everything is correct.", "2 months"),
    "hi": ("आज मैंने रामपुर में 5 घर देखे। रमेश जी के बेटे को बुखार है। उसे PHC भेजा।",
           {"duration_days": "डेढ़ महीने से।", "referred": "हाँ।", "referred_to": "पी एच सी।", "age_years": "30 साल।"},
           "डेढ़ महीने से", "हाँ, सब सही है।", "1.5 months"),
    "bn": ("আজ রামপুরে 5 বাড়ি গেছি। রমেশের ছেলের জ্বর। ওকে PHC তে পাঠিয়েছি।",
           {"duration_days": "পাঁচ মাস", "referred": "হ্যাঁ।", "referred_to": "পি এইচ সি।", "age_years": "30 বছর।"},
           "5 মাস ধরে", "হ্যাঁ সব ঠিক আছে", "5 months"),
}


def to_readback(lang, report, answers):
    reply = call("POST", "/api/visit/start", {"lang": lang, "worker_id": WORKER[lang], "transcript": report, "source": "typed"})
    while reply["next"]["kind"] == "ask":
        field = reply["next"]["path"].split("/")[-1]
        reply = turn(lang, reply, answers[field], {"kind": "answer", "path": reply["next"]["path"], "attempt": 0})
    assert reply["next"]["kind"] == "readback", (lang, reply["next"])
    return reply


def confirm_expecting(reply):
    return {"kind": "confirm", "attempt": 0, "readback": reply["next"]["readback_token"]}


def main():
    health = call("GET", "/api/health")
    caps = call("GET", "/api/capabilities")
    print("health:", health, "| extraction:", caps["extraction"], "| stt:", caps["stt"]["live"], "| tts:", caps["tts"]["live"])
    assert health["ok"] is True and caps["extraction"]["live"] is False and not caps["stt"]["live"] and not caps["tts"]["live"]
    saved = {}
    for lang, (report, answers, said, yes, stored) in CASES.items():
        reply = to_readback(lang, report, answers)
        assert said in reply["next"]["text"], (lang, reply["next"]["text"])
        out = turn(lang, reply, yes, confirm_expecting(reply))
        assert out["intent"] == "confirm" and out["next"]["kind"] == "ready_to_save", (lang, out["intent"], out["next"])
        visit = out["visit"]
        first, again = call("PUT", f"/api/visits/{visit['id']}", visit), call("PUT", f"/api/visits/{visit['id']}", visit)
        assert first["created"] is True and again["created"] is False, (lang, first, again)
        saved[visit["id"]] = stored
        print(f"[{lang}] read-back: {reply['next']['text']}\n     '{yes}' -> {out['intent']} -> saved once; duration {stored!r}")
    # a vague complaint asks what to change and changes nothing; a stale read-back cannot be confirmed
    report, answers, _, yes, _ = CASES["en"]
    reply = to_readback("en", report, answers)
    denied = turn("en", reply, "There is a mistake.", confirm_expecting(reply))
    assert denied["next"]["kind"] == "ask_correction" and denied["visit"]["entries"] == reply["visit"]["entries"], denied["next"]
    corrected = turn("en", reply, "No, it has been three months.", confirm_expecting(reply))
    assert corrected["intent"] == "correct" and " for 3 months" in corrected["next"]["text"], corrected["next"]
    stale = turn("en", corrected, yes, confirm_expecting(reply))
    assert stale["next"]["kind"] == "readback" and stale["visit"]["confirmed_at"] is None, stale["next"]
    print("[en] 'There is a mistake.' -> ask what to change, record unchanged; stale read-back yes -> read back again")
    rows = call("GET", "/api/visits.csv").lstrip("﻿").splitlines()
    header = rows[0].split(",")
    durations = {r.split(",")[0]: r.split(",")[header.index("duration")] for r in rows[1:]}
    days = {r.split(",")[0]: r.split(",")[header.index("duration_days")] for r in rows[1:]}
    for vid, stored in saved.items():
        assert durations[vid] == stored and days[vid] == "", (vid, durations.get(vid), days.get(vid))
    print("export: duration column", [durations[v] for v in saved], "| duration_days", [days[v] for v in saved])
    print("SMOKE OK")


if __name__ == "__main__":
    main()
