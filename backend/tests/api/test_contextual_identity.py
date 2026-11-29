"""Contextual identity API regressions with a mock Ollama transport and real validation/storage."""

import csv
import io
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.incentives import compute_incentives
from app.main import create_app
from app.providers.extract_ollama import OllamaExtractor
from app.schemas import Visit

RECORDED = (
    "I visited one house today in Newtown. His name is Priyanchu Saha. "
    "He has severe Dengu and he is of the age 20 years old."
)
AMBIGUOUS = (
    "I visited 1 house today in Newtown and spoke to Rahul Das. "
    "Someone there has a fever. The patient is 20 years old and was referred to the PHC."
)
AMBIGUOUS_SPELLING = AMBIGUOUS.replace("Rahul Das", "Priyanchu Saha")


def field(value, evidence):
    return {"value": value, "evidence": evidence, "confidence": 0.95}


def extraction(name, *, relation=None, symptoms="fever", age=20, referred_to="PHC", house_phrase="1 house"):
    entry = {"type": "sick_referral", "symptoms": field(symptoms, symptoms)}
    if name is not None:
        entry["person_name"] = field(name, name)
    if age is not None:
        entry["age_years"] = field(age, f"{age} years old")
    if referred_to is not None:
        entry["referred_to"] = field(referred_to, referred_to)
    if relation is not None:
        code, evidence = relation
        entry["relation"] = field(code, evidence)
    return {
        "village": field("Newtown", "Newtown"),
        "households_visited": field(1, house_phrase),
        "entries": [entry],
    }


def mock_ollama(client, draft, *, reply=None):
    """Use the real Ollama mapping and a canned response at the transport boundary."""
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:latest"}]})
        if request.url.path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        payload = json.loads(request.content)
        if "entries" in payload["format"]["properties"]:
            output = draft
        elif reply:
            output = reply
        else:
            output = {"intent": "unclear", "ops": []}
        return httpx.Response(200, json={"message": {"content": json.dumps(output)}})

    client.app.state.providers.extraction_live = OllamaExtractor(
        "http://ollama:11434", "gemma4:latest", transport=httpx.MockTransport(handler)
    )


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def start(client, transcript, draft, *, lang="en", worker="demo-asha-1"):
    mock_ollama(client, draft)
    body = ok(client.post("/api/visit/start", json={
        "lang": lang, "worker_id": worker, "transcript": transcript,
    }))
    assert body["inference"]["reached_ollama"] and not body["inference"]["fallback"]
    return body


def turn(client, body, answer, expecting):
    return client.post("/api/visit/turn", json={
        "lang": body["visit"]["language"], "visit": body["visit"], "transcript": answer, "expecting": expecting,
    })


def patient(body):
    return body["visit"]["entries"][0]


def relation_question(body, attempt=0):
    path = f"entries/{patient(body)['id']}/relation"
    return {"kind": "answer", "path": path, "attempt": attempt}


def readback(body):
    return {"kind": "confirm", "readback": body["next"]["readback_token"]}


TWO_DAYS = {"en": "Two days.", "hi": "दो दिन से।", "bn": "দুই দিন ধরে।"}


def answer_duration(client, body):
    """These reports give no duration, so it is asked after who is ill; a short answer is read without the model."""
    assert body["next"]["kind"] == "ask" and body["next"]["path"].endswith("/duration_days"), body["next"]
    answered = ok(turn(client, body, TWO_DAYS[body["visit"]["language"]], {"kind": "answer", "path": body["next"]["path"]}))
    assert answered["provider"]["extraction"] == "deterministic-duration" and answered["inference"] is None
    assert (patient(answered)["duration_days"]["value"], patient(answered)["duration_days"]["status"]) == (2, "confirmed")
    return answered


def test_recorded_report_does_not_reask_identity_or_age(client):
    body = start(client, RECORDED, extraction(
        "Priyanchu Saha", symptoms="severe Dengu", referred_to=None, house_phrase="one house",
    ))
    entry = patient(body)

    assert entry["person_name"]["value"] == "Priyanchu Saha"
    assert entry["relation"]["value"] == "self" and entry["relation"]["status"] == "confirmed"
    assert entry["age_years"]["value"] == 20 and entry["age_years"]["status"] == "confirmed"
    assert entry["symptoms"]["value"].casefold() == "severe dengu"
    assert body["next"]["kind"] == "ask" and body["next"]["path"].endswith("/duration_days")


def test_single_named_person_with_explicit_pronoun_is_the_patient(client):
    transcript = "I visited 1 house in Newtown and spoke to Rahul Das. He is 25 years old and has a fever."
    body = start(client, transcript, extraction("Rahul Das", age=25, referred_to=None))
    assert patient(body)["relation"]["value"] == "self"
    assert patient(body)["age_years"]["value"] == 25
    assert body["next"]["path"].endswith("/duration_days")


def test_same_named_encounter_does_not_add_an_empty_home_visit(client):
    report = "Today I visited 12 households in Newtown. I visited Rahul Das. He is 25 years old and has a fever."
    draft = extraction("Rahul Das", age=25, referred_to=None)
    draft["households_visited"] = field(12, "12 households")
    draft["entries"].insert(0, {"type": "home_visit", "person_name": field("Rahul Das", "Rahul Das"),
                                "relation": field("self", "Rahul Das")})
    body = start(client, report, draft)
    assert [entry["type"] for entry in body["visit"]["entries"]] == ["sick_referral"]
    answer = ok(turn(client, body, "No", {"kind": "answer", "path": body["next"]["path"]}))
    assert "Home visit" not in answer["next"]["text"]
    assert "still need checking" not in answer["next"]["text"]


@pytest.mark.parametrize("lang,reply", [("en", "Seven years old."), ("hi", "सात साल।"), ("bn", "সাত বছর।")])
def test_short_age_answer_uses_the_open_field_without_model_inference(client, lang, reply):
    reports = {
        "en": ("I visited 1 house in Newtown. Rahul Das's mother has a fever and I referred her to the PHC.", "mother", "fever"),
        "hi": ("Newtown में मैंने 1 house देखा। Rahul Das की माँ को बुखार है और उसे PHC भेजा।", "माँ", "बुखार"),
        "bn": ("Newtown এ আমি 1 house গিয়েছি। Rahul Das এর মা অসুস্থ, জ্বর আছে, PHC পাঠিয়েছি।", "মা", "জ্বর"),
    }
    report, mother, symptom = reports[lang]
    body = start(client, report, extraction("Rahul Das", relation=("mother", mother), symptoms=symptom, age=None), lang=lang)
    body = answer_duration(client, body)
    assert body["next"]["path"].endswith("/age_years")
    result = ok(turn(client, body, reply, {"kind": "answer", "path": body["next"]["path"]}))
    assert result["provider"]["extraction"] == "deterministic-age"
    assert result["inference"] is None
    assert patient(result)["age_years"]["value"] == 7 and patient(result)["age_years"]["status"] == "confirmed"


@pytest.mark.parametrize("reply", ["Seven months.", "She is 7 months old.", "-7 years."])
def test_age_in_wrong_units_or_negative_is_not_confirmed_from_a_clipped_quote(client, reply):
    report = "I visited 1 house in Newtown. Rahul Das's mother has a fever and I referred her to the PHC."
    initial = answer_duration(client, start(client, report, extraction("Rahul Das", relation=("mother", "mother"), age=None)))
    path = initial["next"]["path"]
    assert path.endswith("/age_years")
    mock_ollama(client, {}, reply={"intent": "answer", "ops": [
        {"op": "set", "path": path, "value": 7, "evidence": "Seven" if reply.startswith("Seven") else "7"},
    ]})
    result = ok(turn(client, initial, reply, {"kind": "answer", "path": path}))
    assert patient(result)["age_years"]["status"] != "confirmed"
    assert result["next"]["path"] == path


@pytest.mark.parametrize("utterance,evidence,expected_age", [
    ("Actually, she is nine years old.", "nine years old", 7),
    ("Aman Sen's daughter is nine years old.", "nine years old", 9),
    ("Aman Sen's daughter is older.", "60 years old", 7),
])
def test_multi_patient_corrections_need_current_evidence_and_a_target(client, utterance, evidence, expected_age):
    report = ("I visited two houses in Newtown. Rahul Das's mother is 60 years old. She has a fever and I referred her to the PHC. "
              "Aman Sen's daughter is 7 years old. She has a cough and I referred her to the CHC.")
    draft = extraction("Rahul Das", relation=("mother", "mother"), age=60)
    draft["households_visited"] = field(2, "two houses")
    draft["entries"].append(extraction("Aman Sen", relation=("daughter", "daughter"), age=7,
                                        symptoms="cough", referred_to="CHC")["entries"][0])
    initial = start(client, report, draft)
    path = f"entries/{initial['visit']['entries'][1]['id']}/age_years"
    mock_ollama(client, {}, reply={"intent": "correct", "ops": [
        {"op": "set", "path": path, "value": 60 if evidence.startswith("60") else 9, "evidence": evidence},
    ]})
    amended = ok(turn(client, initial, utterance, readback(initial)))
    assert [entry["age_years"]["value"] for entry in amended["visit"]["entries"]] == [60, expected_age]
    assert amended["visit"]["confirmed_at"] is None


def test_explicit_no_referral_is_recorded_without_referral_incentive(client):
    body = start(client, RECORDED, extraction(
        "Priyanchu Saha", symptoms="severe Dengu", referred_to=None, house_phrase="one house",
    ))
    assert patient(body)["referred_to"]["status"] == "missing"
    body = answer_duration(client, body)
    assert body["next"]["path"].endswith("/referred")
    answer = ok(turn(client, body, "No", {"kind": "answer", "path": body["next"]["path"]}))
    assert patient(answer)["referred_to"]["value"] == "No referral"
    assert patient(answer)["referred_to"]["status"] == "confirmed"
    assert (patient(answer)["referred"]["value"], patient(answer)["referred"]["status"]) == ("no", "confirmed")
    assert "You did not refer Priyanchu Saha." in answer["next"]["text"]
    confirmed = ok(turn(client, answer, "Yes, that's correct.", readback(answer)))
    assert confirmed["next"]["kind"] == "ready_to_save"
    incentives = compute_incentives([Visit.model_validate(confirmed["visit"])])
    assert not incentives.completed and not incentives.pending and not incentives.incomplete


def test_indefinite_patient_keeps_all_other_supported_facts(client):
    transcript = (
        "I visited two houses in Newtown today. One patient is 20 years old and has dengue, "
        "and I referred him to the PHC."
    )
    draft = extraction(None, symptoms="dengue")
    draft["households_visited"] = field(2, "two houses")
    body = start(client, transcript, draft)

    assert body["visit"]["households_visited"]["value"] == 2
    assert body["visit"]["village"]["value"] == "Newtown"
    entry = patient(body)
    for name, value in [("age_years", 20), ("symptoms", "dengue"), ("referred_to", "PHC")]:
        assert (entry[name]["value"], entry[name]["status"]) == (value, "confirmed")
    assert entry["person_name"]["value"] is None
    assert body["next"]["kind"] == "ask" and body["next"]["path"].endswith("/person_name")


def test_model_only_self_claim_cannot_choose_between_two_possible_antecedents(client):
    transcript = (
        "I visited 1 house in Newtown and spoke to Rahul Das and Aman Sen. "
        "He has a fever. The patient is 20 years old and was referred to the PHC."
    )
    body = start(client, transcript, extraction("Rahul Das", relation=("self", "He has a fever")))

    assert patient(body)["relation"]["status"] != "confirmed"
    assert body["next"]["path"].endswith("/relation")


@pytest.mark.parametrize("first,second,answer", [
    ("Rahul Das", "Rahul Dev", "Rahul"),
    ("Priyanchu Saha", "Priyanshu Saha", "Priyanshu Saha"),
])
def test_alias_cannot_merge_two_names_already_in_the_visit(client, first, second, answer):
    transcript = (
        f"I visited 1 house in Newtown and spoke to {first} and {second}. "
        "Someone there has a fever. The patient is 20 years old and was referred to the PHC."
    )
    draft = extraction(first)
    draft["entries"].append(extraction(second)["entries"][0])
    initial = start(client, transcript, draft)
    body = ok(turn(client, initial, answer, relation_question(initial)))

    assert [e["person_name"]["value"] for e in body["visit"]["entries"]] == [first, second]
    assert all(e["relation"]["status"] != "confirmed" for e in body["visit"]["entries"])
    assert body["next"]["kind"] != "identity_check"


def test_third_party_illness_does_not_bind_to_the_named_contact(client):
    body = start(client, "I visited 1 house in Newtown and spoke to Rahul Das. His mother has a fever.",
                 extraction("Rahul Das", relation=("mother", "His mother"), age=None, referred_to=None))
    entry = patient(body)
    assert entry["person_name"]["value"] == "Rahul Das"
    assert entry["relation"]["value"] == "mother" and entry["relation"]["status"] == "confirmed"
    assert "mother" in body["next"]["text"]
    assert body["next"]["path"].endswith("/duration_days")


@pytest.mark.parametrize("lang,answer", [
    ("en", "Rahul"),
    ("en", "RAHUL DAS"),
    ("en", "Rahul himself"),
    ("en", "He himself"),
    ("en", "The same person"),
    ("en", "Rahul is sick"),
    ("en", "Rahul hi bimar hai"),
    ("hi", "Rahul hi bimar hai"),
    ("hi", "Rahul खुद"),
    ("en", "Rahul নিজেই অসুস্থ"),
    ("bn", "Rahul নিজেই অসুস্থ"),
    ("bn", "Rahul নিজেই"),
])
def test_short_identity_answers_use_the_open_question(client, lang, answer):
    initial = start(client, AMBIGUOUS, extraction("Rahul Das"), lang=lang)
    expecting = relation_question(initial)
    assert initial["next"]["kind"] == "ask" and initial["next"]["path"] == expecting["path"]
    clarified = ok(turn(client, initial, answer, expecting))

    entry = patient(clarified)
    assert entry["person_name"]["value"] == "Rahul Das"
    assert entry["relation"]["value"] == "self" and entry["relation"]["status"] == "confirmed"
    assert clarified["next"]["kind"] == "ask" and clarified["next"]["path"].endswith("/duration_days")
    assert entry["relation"]["evidence"] and entry["relation"]["evidence"] in " ".join(clarified["visit"]["transcript"])


@pytest.mark.parametrize("answer", ["Rahul Dev", "Maybe Rahul", "Not Rahul", "His mother or father"])
def test_genuinely_uncertain_answers_do_not_resolve_identity(client, answer):
    initial = start(client, AMBIGUOUS, extraction("Rahul Das"))
    body = ok(turn(client, initial, answer, relation_question(initial)))
    assert patient(body)["person_name"]["value"] == "Rahul Das"
    assert patient(body)["relation"]["status"] != "confirmed"
    assert body["visit"]["confirmed_at"] is None


def test_negated_relative_is_not_accepted_as_affirmative_evidence(client):
    draft = extraction("Rahul Das")
    initial = start(client, AMBIGUOUS, draft)
    expecting = relation_question(initial)
    mock_ollama(client, draft, reply={
        "intent": "answer",
        "ops": [{"op": "set", "path": expecting["path"], "value": "mother", "evidence": "his mother"}],
    })
    body = ok(turn(client, initial, "Not his mother", expecting))

    assert patient(body)["relation"]["status"] != "confirmed"
    assert body["visit"]["confirmed_at"] is None


def test_clipped_negated_symptom_cannot_be_confirmed(client):
    transcript = (
        "I visited 1 house in Newtown and spoke to Rahul Das. "
        "He does not have a fever and is 20 years old."
    )
    body = start(client, transcript, extraction("Rahul Das", referred_to=None))

    entry = patient(body)
    assert entry["symptoms"]["status"] != "confirmed"
    assert entry["relation"]["status"] != "confirmed"
    assert body["next"]["kind"] != "readback"
    assert body["visit"]["confirmed_at"] is None


@pytest.mark.parametrize("decision", ["Yes", "No"])
def test_near_match_gets_focused_confirmation_before_renaming(client, decision):
    initial = start(client, AMBIGUOUS_SPELLING, extraction("Priyanchu Saha"))
    expecting = relation_question(initial)
    assert initial["next"]["path"] == expecting["path"]
    check = ok(turn(client, initial, "Priyanshu saha", expecting))
    assert check["next"]["kind"] == "identity_check", check["next"]
    assert check["next"]["path"] == expecting["path"]
    assert "priyanshu saha" in check["next"]["text"].casefold()
    assert check["next"]["text"] != initial["next"]["text"]
    assert patient(check)["person_name"]["value"] == "Priyanchu Saha"
    assert patient(check)["relation"]["status"] != "confirmed"

    reply = ok(turn(client, check, decision, {
        "kind": "identity", "path": check["next"]["path"], "candidate": check["next"]["candidate"],
    }))
    if decision == "Yes":
        assert patient(reply)["person_name"]["value"].casefold() == "priyanshu saha"
        assert patient(reply)["relation"]["value"] == "self"
        assert patient(reply)["relation"]["status"] == "confirmed"
        assert reply["next"]["kind"] == "ask" and reply["next"]["path"].endswith("/duration_days")
        assert reply["visit"]["confirmed_at"] is None
    else:
        assert patient(reply)["person_name"]["value"] == "Priyanchu Saha"
        assert patient(reply)["relation"]["status"] != "confirmed"
        assert reply["next"]["kind"] == "picker"


def test_unspoken_candidate_cannot_be_confirmed_by_client(client):
    initial = start(client, AMBIGUOUS_SPELLING, extraction("Priyanchu Saha"))
    response = turn(client, initial, "Yes", {
        "kind": "identity", "path": relation_question(initial)["path"], "candidate": "Priyanshu Saha",
    })
    if response.status_code == 422:
        return
    body = ok(response)
    assert patient(body)["person_name"]["value"] == "Priyanchu Saha"
    assert patient(body)["relation"]["status"] != "confirmed"
    assert body["visit"]["confirmed_at"] is None


def test_spelling_correction_after_report_returns_to_outstanding_referral_question(client):
    initial = start(client, RECORDED, extraction(
        "Priyanchu Saha", symptoms="severe Dengu", referred_to=None, house_phrase="one house",
    ))
    referral_path = initial["next"]["path"]
    check = ok(turn(client, initial, "Priyanshu saha", {"kind": "answer", "path": referral_path}))
    assert check["next"]["kind"] == "identity_check"
    reply = ok(turn(client, check, "Yes", {
        "kind": "identity", "path": check["next"]["path"], "candidate": check["next"]["candidate"],
    }))

    assert patient(reply)["person_name"]["value"].casefold() == "priyanshu saha"
    assert patient(reply)["relation"]["value"] == "self"
    assert patient(reply)["age_years"] == patient(initial)["age_years"]
    assert reply["next"]["kind"] == "ask" and reply["next"]["path"] == referral_path
    assert reply["visit"]["confirmed_at"] is None


def test_repeated_unclear_identity_reaches_picker_with_unknown_option(client):
    first = start(client, AMBIGUOUS, extraction("Rahul Das"))
    retry = ok(turn(client, first, "It was somebody", relation_question(first)))
    bounded = ok(turn(client, retry, "I'm still trying to remember", relation_question(first, attempt=1)))
    assert bounded["next"]["kind"] == "picker"
    assert bounded["next"]["path"] == relation_question(first)["path"]
    assert bounded["next"]["text"] != first["next"]["text"]
    assert {"self", "mother"} <= set(bounded["next"]["choices"])
    assert patient(bounded)["relation"]["status"] != "confirmed"
    assert bounded["visit"]["confirmed_at"] is None

    response = client.post("/api/visit/turn", json={
        "lang": "en", "visit": bounded["visit"], "expecting": relation_question(first, attempt=2), "dont_know": True,
    })
    unknown = ok(response)
    assert patient(unknown)["relation"]["value"] is None
    assert unknown["next"]["kind"] == "readback"


def test_identity_recovery_allows_explicitly_naming_another_patient(client):
    initial = start(client, AMBIGUOUS, extraction("Rahul Das"))
    expecting = relation_question(initial, attempt=1)
    bounded = ok(turn(client, initial, "It was somebody else", expecting))
    assert bounded["next"]["kind"] == "picker"
    body = ok(client.post("/api/visit/turn", json={
        "lang": "en", "visit": bounded["visit"], "expecting": relation_question(initial, attempt=2),
        "patient_name": "Fictional Patient",
    }))

    entry = patient(body)
    assert entry["person_name"]["value"] == "Fictional Patient"
    assert entry["relation"]["value"] == "self" and entry["relation"]["status"] == "confirmed"
    assert entry["age_years"] == patient(initial)["age_years"]
    assert entry["symptoms"] == patient(initial)["symptoms"]
    assert body["next"]["kind"] == "ask" and body["next"]["path"].endswith("/duration_days")
    assert body["visit"]["confirmed_at"] is None


def test_corrected_age_requires_fresh_readback_and_persists_once(settings, tmp_path):
    config = settings.model_copy(update={"database_url": f"sqlite:///{tmp_path / 'identity.db'}"})
    with TestClient(create_app(config)) as client:
        worker = client.post("/api/workers", json={
            "display_name": "Fictional QA worker", "village": "Newtown", "language": "en",
        }).json()["id"]
        original = start(client, AMBIGUOUS, extraction("Rahul Das"), worker=worker)
        clarified = answer_duration(client, ok(turn(client, original, "Rahul Das", relation_question(original))))
        age_path = f"entries/{patient(clarified)['id']}/age_years"
        mock_ollama(client, extraction("Rahul Das"), reply={
            "intent": "correct",
            "ops": [{"op": "set", "path": age_path, "value": 22, "evidence": "22"}],
        })
        corrected = ok(turn(client, clarified, "Actually, he is 22, not 20.", readback(clarified)))
        assert patient(corrected)["age_years"]["value"] == 22
        assert patient(corrected)["age_years"]["status"] == "confirmed"
        assert patient(corrected)["person_name"] == patient(clarified)["person_name"]
        assert patient(corrected)["symptoms"] == patient(clarified)["symptoms"]
        assert corrected["next"]["kind"] == "readback" and corrected["visit"]["confirmed_at"] is None
        assert corrected["next"]["readback_token"] != clarified["next"]["readback_token"]
        visit_id = corrected["visit"]["id"]
        assert client.put(f"/api/visits/{visit_id}", json=corrected["visit"]).status_code == 422

        stale = ok(turn(client, corrected, "Yes", readback(clarified)))
        assert stale["next"]["kind"] == "readback" and stale["visit"]["confirmed_at"] is None
        confirmed = ok(turn(client, stale, "Yes", readback(stale)))
        assert confirmed["next"]["kind"] == "ready_to_save"
        assert ok(client.put(f"/api/visits/{visit_id}", json=confirmed["visit"]))["created"]
        assert not ok(client.put(f"/api/visits/{visit_id}", json=confirmed["visit"]))["created"]

    with TestClient(create_app(config)) as restarted:
        visits = ok(restarted.get(f"/api/visits?worker_id={worker}"))
        assert len(visits) == 1
        assert visits[0]["visit"] == confirmed["visit"]
        export = restarted.get("/api/visits.csv")
        assert export.status_code == 200
        rows = list(csv.DictReader(io.StringIO(export.text.lstrip("\ufeff"))))
        matching = [row for row in rows if row["visit_id"] == visit_id and row["entry_type"] == "sick_referral"]
        assert len(matching) == 1
        assert matching[0]["age_years"] == "22" and matching[0]["relation"] == "self"
