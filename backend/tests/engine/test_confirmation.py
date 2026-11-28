"""Server-issued proof that a visit was read back and confirmed with a plain yes, so a client cannot fabricate one."""
from datetime import datetime, timezone

import logging

from fastapi.testclient import TestClient
from sqlalchemy import make_url

from app import db

from app.config import Settings
from app.engine.confirmation import Confirmations, load_key
from app.main import create_app
from app.schemas import Field, Visit

NOW = datetime(2026, 11, 28, 1, 0, 0, 123456, tzinfo=timezone.utc)


def visit():
    return Visit(worker_id="demo-asha-1", language="hi", transcript=["आज रामपुर में बारह घर गई"],
                 village=Field(value="रामपुर", evidence="रामपुर", status="confirmed"),
                 households_visited=Field(value=12, evidence="बारह घर", confidence=0.95, status="confirmed"))


def test_a_visit_confirmed_by_the_server_verifies_also_after_a_json_round_trip():
    c = Confirmations(b"k1")
    v = c.confirm(visit(), NOW)
    assert v.confirmed_at == NOW and v.confirmation_token
    assert c.verified(Visit.model_validate_json(v.model_dump_json()))   # as the browser sends it back


def test_any_change_after_confirmation_breaks_it():
    c = Confirmations(b"k1")
    changes = [
        lambda v: setattr(v.households_visited, "value", 13),
        lambda v: setattr(v.village, "status", "needs_check"),
        lambda v: v.transcript.append("हाँ"),
        lambda v: setattr(v, "confirmed_at", datetime(2026, 1, 1, tzinfo=timezone.utc)),
        lambda v: setattr(v, "worker_id", "demo-asha-2"),
    ]
    for change in changes:
        v = c.confirm(visit(), NOW)
        change(v)
        assert not c.verified(v)


def test_a_fabricated_stamp_or_another_servers_token_does_not_verify():
    v = visit()
    v.confirmed_at = NOW
    assert not Confirmations(b"k1").verified(v)
    assert not Confirmations(b"k1").verified(Confirmations(b"another").confirm(visit(), NOW))


def test_the_read_back_token_is_tied_to_the_recorded_fields_not_to_the_words_that_follow():
    c = Confirmations(b"k1")
    v = visit()
    token = c.readback_token(v)
    later = v.model_copy(deep=True)
    later.transcript.append("हाँ, सही है।")
    assert c.readback_ok(later, token)
    changed = v.model_copy(deep=True)
    changed.households_visited.value = 13
    assert not c.readback_ok(changed, token)
    assert not c.readback_ok(v, None) and not c.readback_ok(v, "forged")


def test_confirmations_survive_a_restart_on_the_same_sqlite_file(tmp_path):
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'bolo.db'}", static_dir=str(tmp_path / "x"), demo_seed=False)
    v = create_app(settings).state.confirmations.confirm(visit(), NOW)
    assert create_app(settings).state.confirmations.verified(v)            # the same server after a restart
    assert (tmp_path / "bolo-confirmation.key").stat().st_mode & 0o777 == 0o600


def test_a_configured_secret_is_shared_by_every_process(tmp_path):
    settings = Settings(database_url="sqlite://", static_dir=str(tmp_path / "x"), demo_seed=False, confirmation_secret="shared")
    v = create_app(settings).state.confirmations.confirm(visit(), NOW)
    assert create_app(settings).state.confirmations.verified(v)


def test_without_a_secret_or_a_database_file_each_process_has_its_own_key(tmp_path):
    settings = Settings(database_url="sqlite://", static_dir=str(tmp_path / "x"), demo_seed=False, data_dir=str(tmp_path / "none"))
    v = create_app(settings).state.confirmations.confirm(visit(), NOW)
    assert not create_app(settings).state.confirmations.verified(v)


def test_the_secret_never_appears_in_the_api(tmp_path):
    settings = Settings(database_url="sqlite://", static_dir=str(tmp_path / "x"), demo_seed=False,
                        confirmation_secret="very-secret-value")
    c = TestClient(create_app(settings))
    assert "very-secret-value" not in c.get("/api/capabilities").text


def test_with_postgres_and_no_secret_the_key_lives_in_the_data_directory_for_every_process(tmp_path):
    url = make_url("postgresql://bolo:pw@db.example.org/bolo")
    first, where = load_key(None, url, str(tmp_path))
    again, _ = load_key(None, url, str(tmp_path))                  # another process, or the same one restarted
    assert first == again and where == str(tmp_path / "bolo-confirmation.key")
    assert (tmp_path / "bolo-confirmation.key").stat().st_mode & 0o777 == 0o600


def test_a_configured_secret_wins_and_no_key_file_is_written(tmp_path):
    key, where = load_key("shared-secret", make_url(f"sqlite:///{tmp_path / 'bolo.db'}"), str(tmp_path))
    assert (key, where) == (b"shared-secret", "CONFIRMATION_SECRET")
    assert not (tmp_path / "bolo-confirmation.key").exists()


def test_confirmations_survive_a_restart_on_the_sqlite_fallback(tmp_path, monkeypatch):
    # PostgreSQL unreachable at startup: visits go to a local SQLite file, and the key is kept beside it
    from tests.test_storage import _closed_port
    monkeypatch.setattr(db, "FALLBACK_DIRS", (tmp_path / "data",))
    settings = Settings(database_url=f"postgresql://bolo:pw@127.0.0.1:{_closed_port()}/bolo", static_dir=str(tmp_path / "x"),
                        demo_seed=False, data_dir=str(tmp_path / "none"))
    v = create_app(settings).state.confirmations.confirm(visit(), NOW)
    assert create_app(settings).state.confirmations.verified(v)
    assert (tmp_path / "data" / "bolo-confirmation.key").exists()


def test_where_the_key_comes_from_is_logged_but_never_the_key(tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="bolo")
    create_app(Settings(database_url="sqlite://", static_dir=str(tmp_path / "x"), demo_seed=False,
                        confirmation_secret="very-secret-value"))
    assert "CONFIRMATION_SECRET" in caplog.text and "very-secret-value" not in caplog.text
