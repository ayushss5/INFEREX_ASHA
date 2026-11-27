import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from benchmark.score import score  # noqa: E402

EXPECTED = {"village": "रामपुर", "households_visited": 12,
            "entries": [{"type": "vaccine_due", "vaccine": "measles", "count": 1}]}


def visit(village="रामपुर", households=12, entries=None):
    return {"village": {"value": village}, "households_visited": {"value": households},
            "entries": entries if entries is not None else [{"type": "vaccine_due", "vaccine": {"value": "measles"}, "count": {"value": 1}}]}


def test_perfect():
    s = score(EXPECTED, visit())
    assert s == {"json_valid": True, "fields_expected": 4, "fields_correct": 4, "hallucinated": 0, "hallucinated_confirmed": 0, "wrong": 0}


def test_wrong_count_from_ignored_self_correction():
    s = score(EXPECTED, visit(entries=[{"type": "vaccine_due", "vaccine": {"value": "measles"}, "count": {"value": 2}}]))
    assert s["fields_correct"] == 3 and s["wrong"] == 1


def test_hallucinated_extra_field():
    entries = [{"type": "vaccine_due", "vaccine": {"value": "measles"}, "count": {"value": 1}, "person_name": {"value": "सुरेश"}}]
    assert score(EXPECTED, visit(entries=entries))["hallucinated"] == 1


def test_missing_field_left_empty_is_correct():
    exp = {"village": None, "households_visited": 5, "entries": []}
    assert score(exp, visit(village=None, households=5, entries=[]))["fields_correct"] == 2
    assert score(exp, visit(village="गढ़ी", households=5, entries=[]))["hallucinated"] == 1


def test_invalid_output():
    assert score(EXPECTED, None)["json_valid"] is False


def test_flagged_hallucination_is_not_counted_as_confirmed():
    exp = {"village": None, "households_visited": 5, "entries": []}
    flagged = {"village": {"value": "गढ़ी", "status": "needs_check"}, "households_visited": {"value": 5, "status": "confirmed"}, "entries": []}
    s = score(exp, flagged)
    assert s["hallucinated"] == 1 and s["hallucinated_confirmed"] == 0
    raw = {"village": {"value": "गढ़ी"}, "households_visited": {"value": 5}, "entries": []}  # no status = nothing checked it
    assert score(exp, raw)["hallucinated_confirmed"] == 1
