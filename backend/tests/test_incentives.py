from datetime import datetime, timezone

import pytest

from app.engine.patch import apply_patch
from app.engine.rules import extract_rules
from app.engine.validate import validate_visit
from app.incentives import LABEL, compute_incentives
from app.schemas import PatchOp

NOW = datetime(2026, 11, 27, tzinfo=timezone.utc)


@pytest.fixture
def scenario(hi):
    return validate_visit(extract_rules(hi.scenario.step("visit_main").transcript, hi, worker_id="w"), hi)


def finish(visit, hi, value, utterance, source):
    path = f"entries/{visit.entries[0].id}/age_years"
    v = apply_patch(visit, [PatchOp(op="set", path=path, value=value, evidence=utterance)], source, NOW)
    v.transcript.append(utterance)
    v = validate_visit(v, hi)
    v.confirmed_at = NOW
    return v


def test_confirmed_complete_visit(scenario, hi):
    s = compute_incentives([finish(scenario, hi, 7, "सात साल।", "clarified")])
    assert (s.earned_inr, s.pending_inr) == (50, 100)
    assert [line.type for line in s.completed] == ["sick_referral"]
    assert [line.type for line in s.pending] == ["vaccine_due"]
    assert s.incomplete == []


def test_dont_know_makes_entry_incomplete(scenario, hi):
    v = finish(scenario, hi, None, "पता नहीं।", "picker")
    s = compute_incentives([v])
    assert s.earned_inr == 0
    assert [i.reason for i in s.incomplete] == ["age_years missing"]
    assert s.incomplete[0].entry_id == v.entries[0].id


def test_unconfirmed_visit_counts_nothing(scenario):
    s = compute_incentives([scenario])
    assert (s.earned_inr, s.pending_inr, s.incomplete) == (0, 0, [])


def test_label_is_exact():
    assert LABEL == "Illustrative sample rates — not official NHM/government rates"
    assert compute_incentives([]).label == LABEL


def test_vaccine_given_multiplies_by_count(scenario, hi):
    v = finish(scenario, hi, 7, "सात साल।", "clarified")
    v.entries[1].type = "vaccine_given"
    v.entries[1].count.value = 3
    assert compute_incentives([v]).earned_inr == 50 + 300
