from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.engine.patch import apply_patch
from app.engine.rules import extract_rules
from app.engine.validate import validate_visit
from app.main import create_app
from app.schemas import PatchOp


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


@pytest.fixture
def confirmed(hi, client):
    """A visit as this server confirms it after a read-back and a yes (signed: a save needs that)."""
    def make(days_ago=0, worker_id="demo-asha-1", age=7):
        v = validate_visit(extract_rules(hi.scenario.step("visit_main").transcript, hi, worker_id=worker_id), hi)
        path = f"entries/{v.entries[0].id}/age_years"
        now = datetime.now(timezone.utc) - timedelta(days=days_ago)
        source = "clarified" if age is not None else "picker"
        v = apply_patch(v, [PatchOp(op="set", path=path, value=age, evidence="सात साल।")], source, now)
        v.transcript.append("सात साल।")
        v = validate_visit(v, hi)
        return client.app.state.confirmations.confirm(v, now)
    return make


@pytest.fixture
def reconfirm(client):
    """A changed visit confirmed again by this server, for tests about what storage does with it (409, 422)."""
    return lambda v: client.app.state.confirmations.confirm(v, v.confirmed_at)
