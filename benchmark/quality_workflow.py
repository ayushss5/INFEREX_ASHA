"""Time the live API workflow and verify the confirmed record in a disposable database."""

import argparse
import json
import statistics
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


REPORTS = {
    "hi": ("आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।",
           "शायद सात साल", "सात साल", "नहीं, तेरह घर थे।", "हाँ, सही है"),
    "bn": ("আজ সোনারপুরে বারোটা বাড়ি গেলাম। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, পি এইচ সি-তে পাঠিয়েছি।",
           "মনে হয় সাত বছর", "সাত বছর", "না, বাড়ি তেরোটা ছিল।", "হ্যাঁ, ঠিক আছে"),
    "en": ("I visited twelve houses in Newtown. Rekha's daughter has had a cough for three days. I sent her to the PHC.",
           "Maybe seven years", "Seven years old", "No, I visited thirteen houses.", "Yes, that's correct."),
}


def run_visit(client, lang, stages, rounds):
    report, uncertain, age, correction, yes = REPORTS[lang]

    def request(stage, method, url, data=None, status=200):
        at = time.perf_counter()
        response = client.request(method, url, json=data)
        stages.append({"stage": stage, "ms": round((time.perf_counter() - at) * 1000, 2), "status": response.status_code})
        if response.status_code != status:
            raise ValueError(f"{stage}: expected HTTP {status}, received {response.status_code}")
        return response

    def run_turn(stage, body, text, expecting):
        reply = request(stage, "POST", "/api/visit/turn",
                        {"lang": lang, "transcript": text, "expecting": expecting, "visit": body["visit"]}).json()
        rec = reply["inference"]
        stages[-1]["engine"] = rec["engine"] if rec else reply["provider"]["extraction"]
        stages[-1]["model_ms"] = rec["model_duration_ms"] if rec else 0
        if reply["provider"]["fell_back"]:
            raise ValueError(f"{stage}: unexpectedly used rules fallback")
        return reply

    def decision(body):
        return {"kind": "confirm", "readback": body["next"]["readback_token"], "attempt": 0}

    def audio(stage, body):
        url = body["next"]["audio_url"]
        if not url:
            raise ValueError(f"{stage}: live audio URL missing")
        response = request(stage, "GET", url)
        if response.content[:4] != b"RIFF":
            raise ValueError(f"{stage}: synthesis did not return RIFF audio")

    worker = request("worker", "POST", "/api/workers",
                     {"display_name": f"Fictional benchmark worker {rounds}", "language": lang}, status=201).json()["id"]
    encoded = {"lang": lang, "worker_id": worker, "transcript": report}
    body = request("extract", "POST", "/api/visit/start", encoded).json()
    if body["inference"]["engine"] != "gemma":
        raise ValueError("extract: expected live Gemma")
    stages[-1]["model_ms"] = body["inference"]["model_duration_ms"]
    question = body["next"]["path"]
    if not question or question.split("/")[-1] != "age_years":
        raise ValueError(f"question: expected age, received {body['next']['text']}")
    audio("question_audio", body)
    asking = {"kind": "answer", "path": question, "attempt": 0}
    hedged = run_turn("uncertain_answer", body, uncertain, asking)
    if hedged["next"]["kind"] != "repeat":
        raise ValueError("an unsure age was accepted")
    current = run_turn("explicit_age_answer", hedged, age, {**asking, "attempt": 1})
    if current["next"]["kind"] != "readback":
        raise ValueError(f"age answer: {current['next']['text']}")
    entries = current["visit"]["entries"]
    if entries[0]["age_years"]["value"] != 7 or entries[0]["age_years"]["status"] != "confirmed":
        raise ValueError("confirmed age differs from the worker's answer")
    audio("readback_audio", current)
    old_token = decision(current)
    corrected = run_turn("correct_count", current, correction, old_token)
    if corrected["visit"]["households_visited"]["value"] != 13 or corrected["visit"]["entries"] != entries:
        raise ValueError("count correction changed the wrong fields")
    if decision(corrected) == old_token:
        raise ValueError("old readback token is still current after a correction")
    stale = run_turn("stale_confirmation", corrected, yes, old_token)
    if stale["visit"]["confirmed_at"] or stale["next"]["kind"] != "readback":
        raise ValueError("stale confirmation accepted")
    audio("corrected_readback_audio", stale)
    visit = stale["visit"]
    target = f"/api/visits/{visit['id']}"
    request("unconfirmed_save", "PUT", target, visit, status=422)
    approved = run_turn("confirm", stale, yes, decision(stale))["visit"]
    if not approved["confirmed_at"]:
        raise ValueError("explicit confirmation was rejected")
    saved = request("database_save", "PUT", target, approved).json()
    duplicate = request("database_duplicate", "PUT", target, approved).json()
    if not saved["created"] or duplicate["created"]:
        raise ValueError("first save or duplicate had incorrect persistence outcome")
    persisted = request("worker_history", "GET", f"/api/visits?worker_id={worker}").json()
    if len(persisted) != 1 or persisted[0]["visit"]["entries"] != entries or persisted[0]["visit"]["households_visited"]["value"] != 13:
        raise ValueError("persisted visit differs from the confirmed visit")
    return worker, approved["id"]


def run(args):
    rows = []
    receipts = []
    with tempfile.TemporaryDirectory(prefix="bolo-quality-workflow-") as directory:
        settings = Settings(database_url=f"sqlite:///{directory}/visits.db", demo_seed=False, static_dir="/nonexistent",
                            ollama_url=args.ollama, ollama_model=args.model, tts_url=args.tts)
        with TestClient(create_app(settings)) as client:
            for round_no in range(args.rounds):
                for lang in args.lang or REPORTS:
                    stages = []
                    start = time.perf_counter()
                    row = {"lang": lang, "round": round_no + 1, "stages": stages}
                    try:
                        receipts.append((row, *run_visit(client, lang, stages, round_no)))
                    except ValueError as problem:
                        row["error"] = str(problem)
                    row["total_ms"] = round((time.perf_counter() - start) * 1000, 2)
                    rows.append(row)
                    print(lang, row.get("error", "accepted once"), row["total_ms"], flush=True)
        with TestClient(create_app(settings)) as restarted:
            for row, worker, visit in receipts:
                saved = restarted.get(f"/api/visits?worker_id={worker}").json()
                row["passed"] = len(saved) == 1 and saved[0]["visit"]["id"] == visit
    passed = [row for row in rows if row.get("passed")]
    stage_names = {stage["stage"] for row in passed for stage in row["stages"]}
    summary = {"passed": len(passed), "cases": len(rows),
               "p50_ms": {name: round(statistics.median(stage["ms"] for row in passed for stage in row["stages"]
                                                       if stage["stage"] == name), 2)
                          for name in sorted(stage_names)}}
    args.out.write_text(json.dumps({"summary": summary, "cases": rows}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 0 if len(passed) == len(rows) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama", default="http://127.0.0.1:11434")
    parser.add_argument("--model", default="gemma4:latest")
    parser.add_argument("--tts", default="http://127.0.0.1:8766")
    parser.add_argument("--lang", action="append", choices=tuple(REPORTS))
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--out", required=True, type=Path)
    raise SystemExit(run(parser.parse_args()))
