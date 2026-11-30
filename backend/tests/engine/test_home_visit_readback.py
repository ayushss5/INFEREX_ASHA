from app.engine.planner import plan_next, readback
from app.engine.validate import validate_visit
from app.schemas import Entry, Field, Visit


def field(value, evidence=None):
    return Field(value=value, evidence=evidence or str(value))


def visit(entries, transcript):
    return Visit(worker_id="worker", language="en", village=field("Siliguri"),
                 households_visited=field(1, "one household"), entries=entries, transcript=[transcript])


def test_repeated_names_in_a_household_do_not_duplicate_visits(en):
    names = ("Anjali", "Ravi", "Meena", "Sunita", "Rani")
    entries = [Entry(type="home_visit", person_name=field(name)) for name in (*names, "Anjali")]
    entries.extend([Entry(type="home_visit"), Entry(type="home_visit", person_name=field("the patient"))])
    result = validate_visit(visit(entries, "One household in Siliguri. I visited Anjali, Ravi, Meena, Sunita, Rani. "
                                          "I saw Anjali again, the patient."), en)
    assert [entry.person_name.value for entry in result.entries] == list(names)
    assert plan_next(result, en, None, None).path == "illness_reported"
    summary = readback(result, en)
    assert summary.startswith("You visited 1 house in Siliguri.")
    assert summary.count("Home visit:") == 5
    for name in names:
        assert summary.count(name) == 1


def test_five_separate_visit_records_keep_their_own_patient(en):
    for name in ("Anjali", "Ravi", "Meena", "Sunita", "Rani"):
        draft = visit([Entry(type="home_visit", person_name=field(name))],
                      f"I visited one household in Siliguri and spoke to {name}.")
        assert readback(validate_visit(draft, en), en) == (
            f"You visited 1 house in Siliguri. Home visit: {name}."
        )


def test_patient_identity_then_age_are_still_required(en):
    entry = Entry(type="sick_referral", person_name=field("the patient"), symptoms=field("fever"), referred_to=field("PHC"))
    draft = visit([entry], "One household in Siliguri. The patient has fever and was sent to PHC.")
    assert plan_next(validate_visit(draft, en), en, None, None).path.endswith("/person_name")
    draft.entries[0].person_name = field("Anjali")
    draft.transcript.append("The name is Anjali.")
    assert plan_next(validate_visit(draft, en), en, None, None).path.endswith("/relation")
    draft.entries[0].relation = Field(value="self", source="picker")
    # no duration was said: how long is asked before the age
    assert plan_next(validate_visit(draft, en), en, None, None).path.endswith("/duration_days")
    draft.entries[0].duration_days = Field(value=2, source="picker")
    assert plan_next(validate_visit(draft, en), en, None, None).path.endswith("/age_years")
    draft.entries[0].relation = Field(source="picker")
    draft.entries[0].age_years = field(7, "about seven")
    draft.transcript.append("About seven.")
    summary = plan_next(validate_visit(draft, en), en, None, None)
    assert summary.kind == "readback"
    assert "Age 7" not in summary.text and "Some details still need checking." in summary.text


def test_empty_extraction_still_asks_for_the_village(en):
    draft = validate_visit(Visit(worker_id="w", language="en", entries=[Entry(type="home_visit")]), en)
    step = plan_next(draft, en, None, None)
    assert step.kind == "ask" and step.path == "village"
