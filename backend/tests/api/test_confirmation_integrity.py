"""A visit is saved only if this server read it back and then heard a plain yes, for exactly the content being saved."""
from fastapi.testclient import TestClient

from app.main import create_app
from tests.api.test_readback_confirmation import gemma_turn


def put(c, visit):
    return c.put(f"/api/visits/{visit['id']}", json=visit)


def at_readback(settings):
    c = TestClient(create_app(settings))
    r = c.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1", "demo": True, "clip_id": "visit_main"}).json()
    r = c.post("/api/visit/turn", json={"lang": "hi", "visit": r["visit"], "demo": True, "clip_id": "answer_age",
                                        "expecting": {"kind": "answer", "path": r["next"]["path"], "attempt": 0}}).json()
    assert r["next"]["kind"] == "readback" and r["next"]["readback_token"]
    return c, r


def say(c, r, text, readback="from-next", live=None):
    c.app.state.providers.extraction_live = live
    token = r["next"].get("readback_token") if readback == "from-next" else readback
    return c.post("/api/visit/turn", json={"lang": "hi", "visit": r["visit"], "transcript": text,
                                           "expecting": {"kind": "confirm", "attempt": 0, "readback": token}}).json()


def rows(c):
    return len(c.get("/api/visits").json())


def test_read_back_then_yes_gives_a_record_the_server_accepts_once(settings):
    c, r = at_readback(settings)
    before = rows(c)
    done = say(c, r, "हाँ, सही है।")
    assert done["next"]["kind"] == "ready_to_save"
    assert done["visit"]["confirmed_at"] and done["visit"]["confirmation_token"]
    first, again = put(c, done["visit"]), put(c, done["visit"])
    assert first.status_code == 200 and first.json()["created"] is True
    assert again.status_code == 200 and again.json()["created"] is False      # duplicate protection still works
    assert rows(c) == before + 1


def test_a_fabricated_confirmation_stamp_is_refused(settings):
    c, r = at_readback(settings)
    before = rows(c)
    forged = {**r["visit"], "confirmed_at": "2026-11-28T01:00:00Z"}
    res = put(c, forged)
    assert res.status_code == 422 and "read" in res.json()["detail"]
    assert rows(c) == before


def test_a_yes_without_the_read_back_is_not_a_confirmation(settings):
    c, r = at_readback(settings)
    out = say(c, r, "हाँ, सही है।", readback=None)
    assert out["next"]["kind"] == "readback" and out["visit"]["confirmed_at"] is None
    assert out["next"]["readback_token"]                                    # read back now; then a yes counts
    assert say(c, out, "हाँ, सही है।")["next"]["kind"] == "ready_to_save"


def test_a_correction_makes_the_earlier_read_back_useless(settings):
    c, r = at_readback(settings)
    old_token = r["next"]["readback_token"]
    corrected = say(c, r, "नहीं, घर तेरह थे।", live=gemma_turn("correct", [("households_visited", 13, "घर तेरह थे")]))
    assert corrected["next"]["kind"] == "readback" and corrected["next"]["readback_token"] != old_token
    stale = say(c, corrected, "हाँ", readback=old_token)
    assert stale["next"]["kind"] == "readback" and stale["visit"]["confirmed_at"] is None
    fresh = say(c, corrected, "हाँ")
    assert fresh["next"]["kind"] == "ready_to_save" and fresh["visit"]["households_visited"]["value"] == 13


def test_confirmed_data_changed_afterwards_is_refused(settings):
    c, r = at_readback(settings)
    done = say(c, r, "हाँ, सही है।")["visit"]
    done["households_visited"]["value"] = 40
    assert put(c, done).status_code == 422


def test_a_different_confirmed_visit_under_an_existing_id_still_conflicts(settings):
    c, r = at_readback(settings)
    first = say(c, r, "हाँ, सही है।")["visit"]
    assert put(c, first).status_code == 200
    c2, r2 = at_readback(settings)          # another visit, confirmed on the same server, reusing the id
    r2["visit"]["id"] = first["id"]
    r2 = c.post("/api/visit/turn", json={"lang": "hi", "visit": r2["visit"], "demo": True, "clip_id": "correct_households",
                                         "expecting": {"kind": "confirm", "attempt": 0}}).json()
    other = say(c, r2, "हाँ, सही है।")["visit"]
    assert other["confirmation_token"] and put(c, other).status_code == 409


def test_turns_on_a_confirmed_visit_are_refused(settings):
    c, r = at_readback(settings)
    done = say(c, r, "हाँ, सही है।")["visit"]
    res = c.post("/api/visit/turn", json={"lang": "hi", "visit": done, "transcript": "नहीं",
                                          "expecting": {"kind": "confirm", "attempt": 0}})
    assert res.status_code == 409
