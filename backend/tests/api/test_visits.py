import csv
import io
from datetime import date, timedelta

from app.api.visits import CSV_COLUMNS


def put(client, visit):
    return client.put(f"/api/visits/{visit.id}", content=visit.model_dump_json(), headers={"content-type": "application/json"})


def test_create_visit(client, confirmed):
    r = put(client, confirmed())
    assert r.status_code == 200 and r.json()["created"] is True


def test_identical_put_is_idempotent(client, confirmed):
    # Review Focus 4: double-tap Save / retry after lost response → exactly one record
    v = confirmed()
    assert put(client, v).json()["created"] is True
    assert put(client, v).json()["created"] is False
    assert len(client.get("/api/visits").json()) == 1


def test_different_payload_same_id_conflicts(client, confirmed):
    v = confirmed()
    put(client, v)
    v.village.value = "अन्य"
    assert put(client, v).status_code == 409


def test_unconfirmed_rejected(client, confirmed):
    v = confirmed()
    v.confirmed_at = None
    assert put(client, v).status_code == 422


def test_id_mismatch_rejected(client, confirmed):
    v = confirmed()
    r = client.put("/api/visits/other", content=v.model_dump_json(), headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_filters(client, confirmed):
    put(client, confirmed(days_ago=0))
    put(client, confirmed(days_ago=10, worker_id="demo-asha-2"))
    put(client, confirmed(days_ago=1, age=None))
    since = (date.today() - timedelta(days=3)).isoformat()
    assert len(client.get("/api/visits", params={"date_from": since}).json()) == 2
    assert len(client.get("/api/visits", params={"worker_id": "demo-asha-2"}).json()) == 1
    incomplete = client.get("/api/visits", params={"complete": "false"}).json()
    assert len(incomplete) == 1 and incomplete[0]["is_complete"] is False


def test_csv_bom_header_and_hindi(client, confirmed):
    put(client, confirmed())
    r = client.get("/api/visits.csv")
    assert r.headers["content-type"].startswith("text/csv")
    body = r.content.decode("utf-8")
    assert body.startswith("﻿")
    rows = list(csv.reader(io.StringIO(body.lstrip("﻿"))))
    assert rows[0] == CSV_COLUMNS
    assert len(rows) == 3  # header + one row per entry
    assert "रमेश जी" in body and "रामपुर" in body


def test_incentives_endpoint(client, confirmed):
    put(client, confirmed())
    s = client.get("/api/incentives", params={"worker_id": "demo-asha-1"}).json()
    assert (s["earned_inr"], s["pending_inr"]) == (50, 100)


def test_seed_workers_and_synthetic_visits(tmp_path):
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    c = TestClient(create_app(Settings(database_url="sqlite://", static_dir=str(tmp_path), demo_seed=True)))
    workers = c.get("/api/workers").json()
    assert [w["display_name"] for w in workers] == ["Sunita (Demo)", "Rekha (Demo)", "Mitali (Demo)"]
    visits = c.get("/api/visits").json()
    assert len(visits) >= 10
    assert all(v["visit"]["is_synthetic"] for v in visits)
    assert sum(not v["is_complete"] for v in visits) == 3
