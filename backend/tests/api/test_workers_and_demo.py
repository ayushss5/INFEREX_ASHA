"""A real worker records real visits under her own name; demo data is only ever demo data, and normal views leave it out."""
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

REPORT = "आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।"


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


@pytest.fixture
def seeded(tmp_path):
    return TestClient(create_app(Settings(database_url=f"sqlite:///{tmp_path}/seeded.db", static_dir=str(tmp_path / "x"),
                                          demo_seed=True)))


def register(c, name="कविता", village="रामपुर", language="hi"):
    return c.post("/api/workers", json={"display_name": name, "village": village, "language": language})


def confirmed_visit(c, worker_id, **extra):
    """A typed Hindi visit, through the real API: report, age answer, read-back, plain yes."""
    body = c.post("/api/visit/start", json={"lang": "hi", "worker_id": worker_id, "transcript": REPORT, "source": "typed",
                                            **extra}).json()
    body = c.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "transcript": "सात साल", "source": "typed",
                                           "expecting": {"kind": "answer", "path": body["next"]["path"], "attempt": 0}}).json()
    assert body["next"]["kind"] == "readback", body["next"]
    body = c.post("/api/visit/turn", json={"lang": "hi", "visit": body["visit"], "transcript": "हाँ", "source": "typed",
                                           "expecting": {"kind": "confirm", "attempt": 0,
                                                         "readback": body["next"]["readback_token"]}}).json()
    assert body["next"]["kind"] == "ready_to_save", body["next"]
    return body["visit"]


def test_a_worker_registers_and_is_listed(client):
    r = register(client)
    assert r.status_code == 201, r.text
    w = r.json()
    assert w["id"].startswith("w-") and w["display_name"] == "कविता" and w["village"] == "रामपुर" and w["language"] == "hi"
    assert w["id"] in [x["id"] for x in client.get("/api/workers").json()]


@pytest.mark.parametrize("body", [
    {"display_name": "", "village": "रामपुर", "language": "hi"},
    {"display_name": "   ", "village": "", "language": "hi"},
    {"display_name": "x" * 61, "village": "", "language": "hi"},
    {"display_name": "कविता", "village": "", "language": "xx"},
])
def test_a_bad_registration_is_refused(client, body):
    assert client.post("/api/workers", json=body).status_code == 422


def test_her_visit_is_saved_under_her_and_appears_in_her_history(client):
    wid = register(client).json()["id"]
    visit = confirmed_visit(client, wid)
    assert visit["is_synthetic"] is False
    r = client.put(f"/api/visits/{visit['id']}", json=visit)
    assert r.status_code == 200 and r.json()["created"] is True
    mine = client.get(f"/api/visits?worker_id={wid}").json()
    assert [x["visit"]["id"] for x in mine] == [visit["id"]] and mine[0]["worker_name"] == "कविता"
    assert client.get(f"/api/incentives?worker_id={wid}").json()["earned_inr"] > 0


def test_a_scripted_clip_makes_the_visit_demo_data(client):
    body = client.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1", "demo": True, "clip_id": "visit_main"}).json()
    assert body["visit"]["is_synthetic"] is True


def test_a_visit_started_in_demo_mode_is_demo_data(client):
    body = client.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1", "transcript": REPORT,
                                                 "source": "typed", "demo": True}).json()
    assert body["visit"]["is_synthetic"] is True


def test_a_typed_or_spoken_visit_is_real_data(client):
    for source in ("typed", "live"):
        body = client.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1", "transcript": REPORT,
                                                     "source": source}).json()
        assert body["visit"]["is_synthetic"] is False


def test_a_live_visit_rejects_demo_clips_and_mode_switches(client):
    start_body = {"lang": "hi", "worker_id": "demo-asha-1"}
    assert client.post("/api/visit/start", json={**start_body, "clip_id": "visit_main"}).status_code == 422
    live = client.post("/api/visit/start", json={**start_body, "transcript": REPORT}).json()
    assert live["provider"]["fell_back"] is True
    turn_body = {"lang": "hi", "visit": live["visit"], "clip_id": "answer_age",
                 "expecting": {"kind": "answer", "path": live["next"]["path"], "attempt": 0}}
    for demo in (False, True):
        assert client.post("/api/visit/turn", json={**turn_body, "demo": demo}).status_code == 422


def test_the_demo_mark_cannot_be_removed_after_confirmation(client):
    visit = confirmed_visit(client, "demo-asha-1", demo=True)
    assert visit["is_synthetic"] is True
    visit["is_synthetic"] = False
    assert client.put(f"/api/visits/{visit['id']}", json=visit).status_code == 422


def test_normal_views_can_leave_demo_data_out(seeded):
    wid = register(seeded).json()["id"]
    real = confirmed_visit(seeded, wid)
    seeded.put(f"/api/visits/{real['id']}", json=real)
    everything = seeded.get("/api/visits").json()
    assert any(x["visit"]["is_synthetic"] for x in everything)
    real_only = seeded.get("/api/visits?include_synthetic=false").json()
    assert [x["visit"]["id"] for x in real_only] == [real["id"]]
    workers = [w["id"] for w in seeded.get("/api/workers?include_demo=false").json()]
    assert workers == [wid]
    csv_text = seeded.get("/api/visits.csv?include_synthetic=false").text
    assert real["id"] in csv_text and csv_text.count("\n") == 2          # header + her one entry row
