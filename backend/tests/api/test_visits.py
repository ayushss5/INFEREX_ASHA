import csv
import io
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.visits import CSV_COLUMNS, store_visit
from app.orm import VisitEntryRow, VisitRow, WorkerRow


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


def test_different_payload_same_id_conflicts(client, confirmed, reconfirm):
    v = confirmed()
    put(client, v)
    v.village.value = "अन्य"
    assert put(client, reconfirm(v)).status_code == 409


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


# --- persistence guarantees (tests/test_postgres.py runs these against PostgreSQL too) ---


def _sessions(client):
    return client.app.state.sessions


def _entry_rows(client, visit_id):
    with _sessions(client)() as s:
        q = select(VisitEntryRow).where(VisitEntryRow.visit_id == visit_id).order_by(VisitEntryRow.position)
        return s.scalars(q).all()


def test_unknown_worker_rejected(client, confirmed):
    r = put(client, confirmed(worker_id="no-such-worker"))
    assert r.status_code == 422
    assert "unknown worker_id" in r.json()["detail"]
    assert client.get("/api/visits").json() == []


def test_worker_removed_mid_save_is_422(client, confirmed, monkeypatch):
    # The worker passes the existence check but is gone by insert time: the foreign key must answer 422, not 500.
    real_get, raced = Session.get, []

    def get(self, entity, ident, **kw):
        found = real_get(self, entity, ident, **kw)
        if entity is WorkerRow and not raced:
            raced.append(ident)
            with _sessions(client)() as other:
                other.execute(delete(WorkerRow).where(WorkerRow.id == ident))
                other.commit()
        return found

    monkeypatch.setattr(Session, "get", get)
    r = put(client, confirmed(worker_id="demo-asha-2"))
    assert raced == ["demo-asha-2"]
    assert r.status_code == 422 and "unknown worker_id" in r.json()["detail"]


def test_duplicate_entry_ids_rejected(client, confirmed, reconfirm):
    v = confirmed()
    v.entries[1].id = v.entries[0].id
    r = put(client, reconfirm(v))
    assert r.status_code == 422 and "entry ids" in r.json()["detail"]


def _race(client, monkeypatch, winner):
    """Another request commits `winner` between this request's existence check and its insert."""
    real_get, raced = Session.get, []

    def get(self, entity, ident, **kw):
        found = real_get(self, entity, ident, **kw)
        if entity is VisitRow and not raced:
            raced.append(ident)
            with _sessions(client)() as other:
                assert store_visit(other, winner, datetime.now(timezone.utc)) is True
        return found

    monkeypatch.setattr(Session, "get", get)
    return raced


def test_concurrent_identical_save_is_idempotent(client, confirmed, monkeypatch):
    v = confirmed()
    raced = _race(client, monkeypatch, v)
    r = put(client, v)
    assert raced == [v.id]
    assert r.status_code == 200 and r.json()["created"] is False
    assert len(client.get("/api/visits").json()) == 1
    assert len(_entry_rows(client, v.id)) == len(v.entries)


def test_concurrent_conflicting_save_is_409(client, confirmed, monkeypatch):
    v = confirmed()
    other = v.model_copy(deep=True)
    other.village.value = "अन्य"
    raced = _race(client, monkeypatch, other)
    r = put(client, v)
    assert raced == [v.id]
    assert r.status_code == 409
    assert [x["visit"]["village"]["value"] for x in client.get("/api/visits").json()] == ["अन्य"]


def test_entries_written_with_visit(client, confirmed):
    v = confirmed()
    put(client, v)
    put(client, v)  # an idempotent retry must not duplicate entries
    rows = _entry_rows(client, v.id)
    assert [(r.entry_id, r.position, r.type) for r in rows] == [(e.id, i, e.type) for i, e in enumerate(v.entries)]
    sick, due = rows
    assert (sick.person_name, sick.relation, sick.age_years, sick.symptoms, sick.duration_days, sick.referred_to) == (
        "रमेश जी", "son", 7, "बुखार", 3, "PHC")
    assert (sick.vaccine, sick.count, sick.needs_attention) == (None, None, False)
    assert (due.vaccine, due.count, due.person_name, due.needs_attention) == ("measles", 1, None, False)


def test_entries_flag_missing_information(client, confirmed):
    v = confirmed(age=None)
    put(client, v)
    sick = _entry_rows(client, v.id)[0]
    assert sick.age_years is None and sick.needs_attention is True


def test_conflicting_save_leaves_entries_untouched(client, confirmed, reconfirm):
    v = confirmed()
    put(client, v)
    changed = v.model_copy(deep=True)
    changed.entries[0].person_name.value = "कोई और"
    assert put(client, reconfirm(changed)).status_code == 409
    assert _entry_rows(client, v.id)[0].person_name == "रमेश जी"


def test_deleting_a_visit_removes_its_entries(client, confirmed):
    v = confirmed()
    put(client, v)
    assert len(_entry_rows(client, v.id)) == len(v.entries) == 2
    with _sessions(client)() as s:
        s.execute(delete(VisitRow).where(VisitRow.id == v.id))  # database-level ON DELETE CASCADE, not the ORM
        s.commit()
    assert _entry_rows(client, v.id) == []


def test_confirmed_at_round_trips_as_utc(client, confirmed):
    v = confirmed()
    put(client, v)
    with _sessions(client)() as s:
        row = s.get(VisitRow, v.id)
        assert row.confirmed_at == v.confirmed_at
        assert row.confirmed_at.utcoffset() == timedelta(0)
        assert row.created_at.utcoffset() == timedelta(0)


def _storage_down(*args, **kwargs):
    raise OperationalError("INSERT INTO visits ...", None, Exception("server closed the connection unexpectedly"))


def test_storage_failure_on_write_is_503(client, confirmed, monkeypatch):
    monkeypatch.setattr(Session, "commit", _storage_down)
    r = put(client, confirmed())
    assert r.status_code == 503
    assert r.json() == {"detail": "storage unavailable, try again"}


def test_storage_failure_on_read_is_503(client, monkeypatch):
    monkeypatch.setattr(Session, "scalars", _storage_down)
    r = client.get("/api/visits")
    assert r.status_code == 503 and r.json() == {"detail": "storage unavailable, try again"}
