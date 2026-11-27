from datetime import datetime, timezone

import pytest

from app.engine.patch import PatchError, apply_patch
from app.engine.rules import extract_rules
from app.schemas import PatchOp

NOW = datetime(2026, 11, 27, tzinfo=timezone.utc)


@pytest.fixture
def visit(hi):
    return extract_rules(hi.scenario.step("visit_main").transcript, hi, worker_id="w")


def test_set_entry_field_records_history(visit):
    sick = visit.entries[0]
    out = apply_patch(visit, [PatchOp(op="set", path=f"entries/{sick.id}/age_years", value=7, evidence="सात साल।")], "clarified", NOW)
    assert out.entries[0].age_years.value == 7
    assert out.entries[0].age_years.source == "clarified"
    assert out.history[-1].model_dump() == {"at": NOW, "path": f"entries/{sick.id}/age_years", "old": None, "new": 7, "source": "clarified"}
    assert visit.entries[0].age_years.value is None  # input not mutated


def test_set_visit_field(visit):
    out = apply_patch(visit, [PatchOp(op="set", path="households_visited", value=13, evidence="x")], "corrected", NOW)
    assert out.households_visited.value == 13
    assert out.history[-1].old == 12


def test_add_and_remove_entry(visit):
    out = apply_patch(visit, [PatchOp(op="add_entry", path="entries", value={"type": "home_visit"})], "corrected", NOW)
    assert len(out.entries) == 3
    out = apply_patch(out, [PatchOp(op="remove_entry", path=f"entries/{out.entries[2].id}")], "corrected", NOW)
    assert len(out.entries) == 2


def test_patch_on_confirmed_visit_raises(visit):
    visit.confirmed_at = NOW
    with pytest.raises(PatchError):
        apply_patch(visit, [PatchOp(op="set", path="village", value="x")], "corrected", NOW)


def test_unknown_path_raises(visit):
    with pytest.raises(PatchError):
        apply_patch(visit, [PatchOp(op="set", path="entries/nope/age_years", value=1)], "corrected", NOW)
    with pytest.raises(PatchError):
        apply_patch(visit, [PatchOp(op="set", path="diagnosis", value="x")], "corrected", NOW)
