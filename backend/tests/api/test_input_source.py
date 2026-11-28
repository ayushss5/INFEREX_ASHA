"""How each utterance was given (spoken, typed, scripted clip, picker) is kept with the visit, as the client declared it."""
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api.visits import store_visit
from app.main import create_app
from app.schemas import Visit

REPORT = "आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।"


def start(c, **body):
    r = c.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1", **body})
    assert r.status_code == 200, r.text
    return r.json()


def turn(c, r, **body):
    exp = {"kind": "answer", "path": r["next"]["path"], "attempt": 0}
    res = c.post("/api/visit/turn", json={"lang": "hi", "visit": r["visit"], "expecting": exp, **body})
    assert res.status_code == 200, res.text
    return res.json()


def test_a_spoken_report_is_stored_as_spoken_and_a_typed_answer_as_typed(settings):
    c = TestClient(create_app(settings))
    r = start(c, transcript=REPORT, source="live")
    assert r["source"] == "live" and r["visit"]["transcript_sources"] == ["live"]
    r = turn(c, r, transcript="सात साल", source="typed")
    assert r["source"] == "typed" and r["visit"]["transcript_sources"] == ["live", "typed"]


def test_the_same_words_are_labelled_by_how_they_were_given_not_by_what_they_say(settings):
    c = TestClient(create_app(settings))
    assert start(c, transcript=REPORT, source="live")["visit"]["transcript_sources"] == ["live"]
    assert start(c, transcript=REPORT, source="typed")["visit"]["transcript_sources"] == ["typed"]


def test_a_client_that_does_not_say_is_treated_as_typed(settings):
    c = TestClient(create_app(settings))
    r = start(c, transcript=REPORT)
    assert r["source"] == "typed" and r["visit"]["transcript_sources"] == ["typed"]


def test_a_scripted_clip_is_scripted_whatever_the_client_claims(settings):
    c = TestClient(create_app(settings))
    r = start(c, demo=True, clip_id="visit_main", source="live")
    assert r["source"] == "scripted" and r["visit"]["transcript_sources"] == ["scripted"]


def test_a_yes_tapped_on_screen_is_a_picker_reply_and_a_number_pick_adds_no_words(settings):
    c = TestClient(create_app(settings))
    r = start(c, transcript=REPORT, source="live")
    r = turn(c, r, picker_value=7)
    assert r["visit"]["transcript_sources"] == ["live"] and len(r["visit"]["transcript"]) == 1
    res = c.post("/api/visit/turn", json={"lang": "hi", "visit": r["visit"], "transcript": "हाँ", "source": "picker",
                                          "expecting": {"kind": "confirm", "attempt": 0}}).json()
    assert res["visit"]["transcript_sources"] == ["live", "picker"]


def test_sources_are_kept_in_the_saved_record(settings):
    c = TestClient(create_app(settings))
    r = turn(c, start(c, transcript=REPORT, source="live"), transcript="सात साल", source="typed")
    v = Visit(**r["visit"])
    v.confirmed_at = datetime.now(timezone.utc)
    with c.app.state.sessions() as session:
        store_visit(session, v, datetime.now(timezone.utc))
    stored = next(x["visit"] for x in c.get("/api/visits").json() if x["visit"]["id"] == v.id)
    assert stored["transcript_sources"] == ["live", "typed"]
