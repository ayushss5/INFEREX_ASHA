"""Read-back corrections with real Gemma: each case starts a fresh visit (Gemma reads the report), reaches the read-back,
says the correction, and checks the outcome. "accept" cases must change exactly the named field to the new value, keep
everything else, issue a fresh read-back and make the old one unusable; "refuse" cases must not confirm any new value.

Run from backend/:  PYTHONPATH=. .venv/bin/python -W ignore ../benchmark/conversation/correction_reliability.py
"""
import tempfile
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app

REPORTS = {
    "hi": ("आज सीतापुर में आठ घर गई। गीता की बेटी को दो दिन से दस्त है, सी एच सी भेजा।", {"age_years": "सात साल"}, "हाँ"),
    "en": ("Today I visited eight houses in Newtown. Gita's daughter has had diarrhoea for two days. I sent her to the CHC. "
           "She is seven years old.", {"age_years": "Seven years."}, "Yes."),
    "bn": ("আজ লক্ষ্মীপুরে আটটা বাড়ি গেলাম। গীতার মেয়ের দুই দিন ধরে পেট খারাপ, সি এইচ সি-তে পাঠিয়েছি।", {"age_years": "সাত বছর"}, "হ্যাঁ"),
}
CASES = [  # (lang, correction, expected: ("accept", field, value) or ("refuse", field))
    ("hi", "नहीं, घर नौ थे", ("accept", "households_visited", 9)),
    ("hi", "घर नौ थे", ("accept", "households_visited", 9)),
    ("hi", "नहीं, नौ घर थे", ("accept", "households_visited", 9)),
    ("hi", "आठ नहीं, नौ घर थे", ("accept", "households_visited", 9)),
    ("hi", "मैंने नौ घर देखे", ("accept", "households_visited", 9)),
    ("hi", "घर आठ नहीं नौ थे", ("accept", "households_visited", 9)),
    ("hi", "हाँ, लेकिन उम्र आठ साल है", ("accept", "age_years", 8)),
    ("hi", "नहीं, तीन दिन से", ("accept", "duration_days", 3)),
    ("hi", "घर नौ नहीं थे", ("refuse", "households_visited")),
    ("hi", "आठ या नौ घर", ("refuse", "households_visited")),
    ("en", "No, I visited nine houses.", ("accept", "households_visited", 9)),
    ("en", "Nine houses, not eight.", ("accept", "households_visited", 9)),
    ("en", "Not eight houses, nine.", ("accept", "households_visited", 9)),
    ("en", "Yes, but she is eight years old.", ("accept", "age_years", 8)),
    ("en", "Not nine houses.", ("refuse", "households_visited")),
    ("en", "Eight or nine houses.", ("refuse", "households_visited")),
    ("bn", "না, বাড়ি নয়টা ছিল", ("accept", "households_visited", 9)),
    ("bn", "নয়টা বাড়ি", ("accept", "households_visited", 9)),
    ("bn", "না, নয়টা বাড়ি গিয়েছিলাম", ("accept", "households_visited", 9)),
    ("bn", "হ্যাঁ, কিন্তু বয়স আট বছর", ("accept", "age_years", 8)),
    ("bn", "আটটা না নয়টা বাড়ি", ("accept", "households_visited", 9)),
]
FIELDS = ("person_name", "relation", "age_years", "symptoms", "duration_days", "referred", "referred_to")

d = tempfile.mkdtemp()
c = TestClient(create_app(Settings(database_url=f"sqlite:///{d}/r.db", data_dir=d, static_dir=d, demo_seed=False, gemma_enabled=True,
                                   extraction_provider="ollama", ollama_url="http://127.0.0.1:11434", gemma_timeout_s=90)))


def get(visit, field):
    f = visit[field] if field in ("village", "households_visited") else visit["entries"][0][field]
    return f["value"], f["status"]


failures = 0
for lang, correction, expected in CASES:
    report, answers, yes = REPORTS[lang]
    body = c.post("/api/visit/start", json={"lang": lang, "worker_id": "demo-asha-1", "transcript": report}).json()
    while body["next"]["kind"] in ("ask", "repeat"):
        path = body["next"]["path"]
        body = c.post("/api/visit/turn", json={"lang": lang, "visit": body["visit"], "transcript": answers.get(path.split("/")[-1], ""),
                      "expecting": {"kind": "answer", "path": path, "attempt": 0}}).json() if path.split("/")[-1] in answers else None
        if body is None:
            break
    if body is None or body["next"]["kind"] != "readback":
        print(f"SETUP  {lang} {correction!r}: the report did not reach a read-back"); failures += 1; continue
    before, token = body["visit"], body["next"]["readback_token"]
    r = c.post("/api/visit/turn", json={"lang": lang, "visit": before, "transcript": correction,
                                        "expecting": {"kind": "confirm", "attempt": 0, "readback": token}}).json()
    after = r["visit"]
    field = expected[1]
    others = [f for f in ("households_visited", "village") if f != field] + [f for f in FIELDS if f != field]
    unchanged = all(get(after, f) == get(before, f) for f in others)
    if expected[0] == "accept":
        stale = c.post("/api/visit/turn", json={"lang": lang, "visit": after, "transcript": yes,
                                                "expecting": {"kind": "confirm", "attempt": 0, "readback": token}}).json()
        ok = (get(after, field) == (expected[2], "confirmed") and unchanged and r["next"]["kind"] == "readback"
              and r["next"]["readback_token"] != token and str(expected[2]) in r["next"]["text"]
              and stale["next"]["kind"] != "ready_to_save" and stale["visit"]["confirmed_at"] is None)
    else:
        value, status = get(after, field)
        ok = unchanged and (value == get(before, field)[0] or status != "confirmed") and r["next"]["kind"] != "ready_to_save"
    failures += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {lang} {correction!r:34s} expect {expected[0]:6s} -> by {r['provider']['extraction']:24s} "
          f"intent={r['intent']:8s} {field}={get(after, field)} next={r['next']['kind']}", flush=True)
print(f"\n{len(CASES) - failures} of {len(CASES)} passed")
