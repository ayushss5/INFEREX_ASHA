import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.engine.rules import extract_rules
from app.engine.validate import validate_visit
from app.lang.packs import load_pack
from app.main import create_app
from app.providers import registry
from app.providers.base import ProviderError
from app.providers.extract_ollama import OllamaExtractor

DRAFT = {
    "village": {"value": "रामपुर", "evidence": "रामपुर में", "confidence": 0.95},
    "households_visited": {"value": 12, "evidence": "बारह घर", "confidence": 0.9},
    "entries": [
        {"type": "sick_referral",
         "person_name": {"value": "सुरेश", "evidence": "सुरेश", "confidence": 0.9},  # invented: not in transcript
         "symptoms": {"value": "बुखार", "evidence": "बुखार है", "confidence": 0.9}},
    ],
}


def chat_reply(content: dict | str):
    body = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    return {"model": "m", "message": {"role": "assistant", "content": body}, "done": True}


def make(handler):
    seen = []

    def wrapped(request: httpx.Request):
        seen.append(request)
        return handler(request)

    return OllamaExtractor("http://ollama:11434", "qwen3:8b", transport=httpx.MockTransport(wrapped)), seen


async def test_request_disables_thinking_and_constrains_format(hi):
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    await ex.extract(hi.scenario.step("visit_main").transcript, hi, "w")
    body = json.loads(seen[0].content)
    assert seen[0].url.path == "/api/chat"
    assert body["think"] is False and body["stream"] is False
    assert isinstance(body["format"], dict) and body["format"]["type"] == "object"
    assert body["options"]["temperature"] == 0
    assert "Hindi" in body["messages"][0]["content"]


async def test_invented_name_is_cleared_by_validation(hi):
    ex, _ = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    transcript = hi.scenario.step("visit_main").transcript
    visit = await ex.extract(transcript, hi, "w")
    visit.transcript = [transcript]
    visit = validate_visit(visit, hi)
    assert visit.village.value == "रामपुर" and visit.village.status == "confirmed"
    assert visit.entries[0].person_name.value is None and visit.entries[0].person_name.status == "missing"


async def test_malformed_json_raises_provider_error(hi):
    ex, _ = make(lambda r: httpx.Response(200, json=chat_reply("not json {")))
    with pytest.raises(ProviderError):
        await ex.extract("x", hi, "w")


async def test_http_error_raises_provider_error(hi):
    ex, _ = make(lambda r: httpx.Response(500, json={"error": "boom"}))
    with pytest.raises(ProviderError):
        await ex.extract("x", hi, "w")


async def test_plain_yes_no_handled_locally_without_model(hi):
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply({"intent": "correct", "ops": []})))
    from app.engine.rules import extract_rules
    v = extract_rules(hi.scenario.step("visit_main").transcript, hi)
    r = await ex.interpret(v, "हाँ, सही है।", {"kind": "confirm", "attempt": 0}, hi)
    assert r.intent == "confirm" and seen == []


async def test_correction_goes_to_model(hi):
    from app.engine.rules import extract_rules
    v = extract_rules(hi.scenario.step("visit_main").transcript, hi)
    reply = {"intent": "correct", "ops": [{"op": "set", "path": "households_visited", "value": 13, "evidence": "घर तेरह थे"}]}
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(reply)))
    r = await ex.interpret(v, "नहीं, घर तेरह थे।", {"kind": "confirm", "attempt": 0}, hi)
    assert r.intent == "correct" and r.ops[0].value == 13 and len(seen) == 1


async def test_available_checks_model_in_tags():
    ex, _ = make(lambda r: httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]}))
    assert await ex.available() is True
    ex2, _ = make(lambda r: httpx.Response(200, json={"models": [{"name": "other"}]}))
    assert await ex2.available() is False


def test_timeout_falls_back_to_rules(settings, monkeypatch):
    import asyncio

    class Slow:
        name, live = "ollama:slow", True

        async def available(self):
            return True

        async def extract(self, *a):
            await asyncio.sleep(1)

    client = TestClient(create_app(settings))
    client.app.state.providers.extraction_live = Slow()
    client.app.state.providers.live_timeout_s = 0.05
    r = client.post("/api/visit/start", json={"lang": "hi", "worker_id": "w", "transcript": load_pack("hi").scenario.step("visit_main").transcript}).json()
    assert r["provider"] == {"extraction": "rules", "fell_back": True}


def test_resolve_uses_ollama_only_when_configured(settings):
    from app.config import Settings
    assert registry.resolve(settings).extraction_live is None
    s = Settings(database_url="sqlite://", ollama_url="http://x:11434", extraction_provider="auto", gemma_enabled=True)
    assert registry.resolve(s).extraction_live.name == "ollama:gemma4:latest"
    s = Settings(database_url="sqlite://", ollama_url="http://x:11434", extraction_provider="rules", gemma_enabled=True)
    assert registry.resolve(s).extraction_live is None


async def test_model_op_without_evidence_is_not_backfilled(hi):
    from app.engine.rules import extract_rules
    v = extract_rules(hi.scenario.step("visit_main").transcript, hi)
    reply = {"intent": "correct", "ops": [{"op": "set", "path": "households_visited", "value": 13, "evidence": ""}]}
    ex, _ = make(lambda r: httpx.Response(200, json=chat_reply(reply)))
    r = await ex.interpret(v, "नहीं, घर तेरह थे।", {"kind": "confirm", "attempt": 0}, hi)
    assert r.ops[0].evidence is None


async def test_schema_forces_every_field_to_be_decided(hi):
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    await ex.extract("x", hi, "w")
    schema = json.loads(seen[0].content)["format"]
    assert set(schema["required"]) == {"village", "households_visited", "entries"}
    field = schema["$defs"]["DraftField"]
    assert set(field["required"]) == {"value", "evidence", "confidence", "unknown"}
    entry = schema["$defs"]["DraftEntry"]
    assert set(entry["required"]) >= {"type", "person_name", "relation", "age_years", "vaccine", "count", "symptoms", "duration_days", "referred_to"}


async def test_placeholder_values_are_treated_as_not_said(hi):
    draft = {"village": {"value": "N/A", "evidence": "N/A", "confidence": 1.0},
             "households_visited": {"value": "unknown", "evidence": "", "confidence": 1.0},
             "entries": [{"type": "vaccine_due", "vaccine": {"value": "measles", "evidence": "खसरे का टीका", "confidence": 1},
                          "relation": {"value": "n/a", "evidence": "n/a", "confidence": 1}, "symptoms": {"value": "-", "evidence": "", "confidence": 1}}]}
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(draft)))
    v = await ex.extract("आज दो बच्चों का खसरे का टीका बाकी है।", hi, "w")
    assert v.village.value is None and v.households_visited.value is None
    assert v.entries[0].relation.value is None and v.entries[0].symptoms.value is None
    assert v.entries[0].vaccine.value == "measles"
    assert "null" in json.loads(seen[0].content)["messages"][0]["content"]


async def test_model_values_are_mapped_to_canonical_terms(hi):
    draft = {"village": {"value": "रामपुर", "evidence": "रामपुर में", "confidence": 0.9},
             "households_visited": {"value": 0, "evidence": "शून्य घर", "confidence": 0.9},
             "entries": [{"type": "sick_referral",
                          "person_name": {"value": "रेखा", "evidence": "रेखा की माँ", "confidence": 0.9},
                          "relation": {"value": "माँ", "evidence": "रेखा की माँ", "confidence": 0.9},
                          "referred_to": {"value": "पी एच सी", "evidence": "पी एच सी भेजा", "confidence": 0.9}},
                         {"type": "vaccine_due", "vaccine": {"value": "खसरे", "evidence": "खसरे का टीका", "confidence": 0.9}}]}
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(draft)))
    v = await ex.extract("आज रामपुर में शून्य घर गई। रेखा की माँ को खांसी है, पी एच सी भेजा।", hi, "w")
    sick, due = v.entries
    assert sick.referred_to.value == "PHC" and sick.relation.value == "mother" and due.vaccine.value == "measles"
    assert sick.person_name.value == "रेखा"
    assert "without relation words" in json.loads(seen[0].content)["messages"][0]["content"]


async def test_requests_keep_the_model_loaded(hi):
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    await ex.extract("x", hi, "w")
    assert json.loads(seen[0].content)["keep_alive"] == "30m"


async def test_first_successful_probe_warms_the_model_once():
    def handler(r):
        if r.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]})
        return httpx.Response(200, json={"done": True})
    ex, seen = make(handler)
    assert await ex.available() is True
    await ex.warm_up_task
    ex._available = (0.0, False)  # expire the cache: a second probe must not warm again
    assert await ex.available() is True
    warms = [r for r in seen if r.url.path == "/api/generate"]
    assert len(warms) == 1
    assert json.loads(warms[0].content) == {"model": "qwen3:8b", "keep_alive": "30m"}


async def test_correction_paths_are_constrained_and_cleaned(hi):
    from app.engine.rules import extract_rules
    v = extract_rules(hi.scenario.step("visit_main").transcript, hi)
    reply = {"intent": "correct", "ops": [{"op": "set", "path": "[households_visited]", "value": 9, "evidence": "घर नौ थे"}]}
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(reply)))
    r = await ex.interpret(v, "नहीं, घर नौ थे", {"kind": "confirm", "attempt": 0}, hi)
    assert [(o.path, o.value) for o in r.ops] == [("households_visited", 9)]      # real Gemma output had brackets
    schema = json.loads(seen[0].content)["format"]
    allowed = schema["$defs"]["DraftOp"]["properties"]["path"]["enum"]
    assert "households_visited" in allowed and f"entries/{v.entries[0].id}/age_years" in allowed
    assert all(not p.startswith("[") for p in allowed)


async def test_a_failed_probe_is_retried_after_five_seconds_not_thirty(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr("app.providers.extract_ollama.time.monotonic", lambda: clock["t"])
    state = {"up": False}

    def handler(r):
        if not state["up"]:
            raise httpx.ConnectError("blip")
        if r.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]})
        return httpx.Response(200, json={})
    ex, _ = make(handler)
    assert await ex.available() is False
    state["up"] = True
    clock["t"] += 3
    assert await ex.available() is False      # failure still cached briefly
    clock["t"] += 3
    assert await ex.available() is True       # re-probed after 5 s, not 30
    state["up"] = False
    clock["t"] += 20
    assert await ex.available() is True       # success stays cached for 30 s


async def test_an_answer_to_the_open_question_is_an_answer_not_a_correction(hi):
    from app.engine.rules import extract_rules
    v = extract_rules(hi.scenario.step("visit_main").transcript, hi)
    path = f"entries/{v.entries[0].id}/age_years"
    reply = {"intent": "correct", "ops": [{"op": "set", "path": path, "value": 7, "evidence": "सात साल"}]}  # real Gemma did this
    ex, _ = make(lambda r: httpx.Response(200, json=chat_reply(reply)))
    r = await ex.interpret(v, "सात साल", {"kind": "answer", "path": path, "attempt": 0}, hi)
    assert r.intent == "answer" and r.ops[0].path == path
    other = {"intent": "correct", "ops": [{"op": "set", "path": "households_visited", "value": 9, "evidence": "घर नौ"}]}
    ex, _ = make(lambda r: httpx.Response(200, json=chat_reply(other)))
    r = await ex.interpret(v, "घर नौ थे", {"kind": "answer", "path": path, "attempt": 0}, hi)
    assert r.intent == "correct"   # changing a different field while a question is open is still a correction


async def test_model_also_sees_number_words_as_digits(bn):
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    await ex.extract("আজ সোনারপুরে নয়টা বাড়ি গেলাম।", bn, "w")
    user = json.loads(seen[0].content)["messages"][1]["content"]
    assert user.startswith("আজ সোনারপুরে নয়টা বাড়ি গেলাম।")      # the original report comes first, for evidence
    assert "9 বাড়ি" in user                                     # Gemma misread classifier numbers (নয়টা) as 1 without this


async def test_model_can_mark_a_value_the_worker_said_she_does_not_know(hi):
    draft = {"village": {"value": "रामपुर", "evidence": "रामपुर में", "confidence": 0.9},
             "households_visited": {"value": 12, "evidence": "बारह घर", "confidence": 0.9},
             "entries": [{"type": "sick_referral", "person_name": {"value": "रमेश जी", "evidence": "रमेश जी", "confidence": 0.9},
                          "age_years": {"value": None, "unknown": True, "evidence": "उम्र मुझे नहीं पता", "confidence": 0.9}}]}
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(draft)))
    v = await ex.extract("x", hi, "w")
    assert v.entries[0].age_years.value is None and v.entries[0].age_years.source == "said_unknown"
    schema = json.loads(seen[0].content)["format"]
    assert "unknown" in schema["$defs"]["DraftField"]["required"]


async def test_each_entry_type_only_carries_its_own_fields(hi):
    """Fewer forced fields = fewer output tokens (≈15–29% faster on real Gemma) without letting any field be skipped."""
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    await ex.extract("x", hi, "w")
    items = json.loads(seen[0].content)["format"]["properties"]["entries"]["items"]["anyOf"]
    by_type = {i["properties"]["type"]["const"]: set(i["required"]) for i in items}
    # patient_name is set by the app from her answers, never asked of Gemma (with it, Gemma confused who is whose relative)
    assert by_type["sick_referral"] == {"type", "person_name", "relation", "age_years", "symptoms", "duration_days",
                                        "referred", "referred_to"}
    assert by_type["vaccine_due"] == by_type["vaccine_given"] == {"type", "vaccine", "count", "person_name", "age_years"}
    assert by_type["home_visit"] == {"type", "person_name", "relation"}
    assert by_type["newborn"] == {"type", "person_name", "baby_age_days", "delivery_place", "breastfeeding", "symptoms", "referred_to"}
    assert by_type["pregnancy"] >= {"type", "person_name", "pregnancy_month", "anc_checkups"}
    assert by_type["child"] >= {"type", "person_name", "child_age_months", "immunization_up_to_date"}
    defs = json.loads(seen[0].content)["format"]["$defs"]
    allowed = {"#/$defs/DraftField", "#/$defs/DraftRelation"} | {f"#/$defs/{d}" for d in defs if d.startswith("Draft_")}
    for i in items:   # every listed field is a required object, never nullable (nullable made Gemma return all-null)
        assert all(v.get("$ref") in allowed for k, v in i["properties"].items() if k != "type")
    # a fixed-answer field can only take one of its answers
    assert defs["Draft_delivery_place"]["properties"]["value"]["anyOf"][0]["enum"] == ["home", "facility"]
    assert defs["Draft_breastfeeding"]["properties"]["value"]["anyOf"][0]["enum"] == ["yes", "no"]


async def test_relation_can_only_be_a_relation_the_app_records(hi):
    # Gemma once returned "nephew" for a misheard "মেয়ের": the output format itself now rules that out
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    await ex.extract("x", hi, "w")
    fmt = json.loads(seen[0].content)["format"]
    value = fmt["$defs"]["DraftRelation"]["properties"]["value"]["anyOf"]
    assert {"type": "null"} in value
    # no brother or sister from a Hindi or Bengali report: "भाई" / "ভাই" is also an honorific ("রহিম ভাই")
    assert next(a["enum"] for a in value if "enum" in a) == [
        "son", "daughter", "wife", "husband", "mother", "father", "grandson", "granddaughter", "daughter_in_law"]
    for item in fmt["properties"]["entries"]["items"]["anyOf"]:
        if "relation" in item["properties"]:
            assert item["properties"]["relation"] == {"$ref": "#/$defs/DraftRelation"}


async def test_english_schema_can_represent_the_named_patient_without_inventing_a_referral(en):
    utterance = "I visited Rahul Das. He is 25 years old and has a fever."
    draft = {"entries": [{"type": "sick_referral", "person_name": {"value": "Rahul Das", "evidence": "Rahul Das"},
                          "relation": {"value": "self", "evidence": "Rahul Das. He is 25 years old and has a fever"},
                          "symptoms": {"value": "fever", "evidence": "fever"}}]}
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(draft)))
    visit = await ex.extract(utterance, en, "w")
    body = json.loads(seen[0].content)
    schema = body["format"]["$defs"]["DraftRelation"]["properties"]["value"]["anyOf"]
    assert "self" in next(branch["enum"] for branch in schema if "enum" in branch)
    assert "nephew" not in next(branch["enum"] for branch in schema if "enum" in branch)
    assert "Leave referred_to empty when no referral destination was stated" in body["messages"][0]["content"]
    entry = visit.entries[0]
    assert entry.relation.value == "self" and entry.referred_to.value is None


async def test_turn_context_contains_the_question_and_bounded_prior_utterances(en):
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply({"intent": "unclear", "ops": []})))
    visit = extract_rules("I visited twelve houses in Rampur. Rahul's son has a fever and I sent him to the PHC.", en)
    answer = "Rahul himself"
    visit.transcript = ["original report", "outdated clarification", "recent change", "another reply", answer]
    path = f"entries/{visit.entries[0].id}/relation"
    await ex.interpret(visit, answer, {"kind": "answer", "path": path, "attempt": 0}, en)
    system, user = (message["content"] for message in json.loads(seen[0].content)["messages"])
    assert ("Is Rahul the one who is unwell, or someone else in the family? If someone else, how are they related to "
            "Rahul?") in system and path in system
    assert '["original report", "recent change", "another reply"]' in system
    assert "outdated clarification" not in system and answer not in system
    assert user.startswith(answer)


async def test_turn_prompt_names_the_relations_including_the_patient_themself(hi):
    seen_system = []

    def handler(r):
        seen_system.append(json.loads(r.content)["messages"][0]["content"])
        return httpx.Response(200, json=chat_reply({"intent": "unclear", "ops": []}))
    ex, _ = make(handler)
    visit = validate_visit(extract_rules(hi.scenario.step("visit_main").transcript, hi), hi)
    await ex.interpret(visit, "ओह पता है वो", {"kind": "answer", "path": f"entries/{visit.entries[0].id}/relation", "attempt": 0}, hi)
    assert "self (the named person is the patient)" in seen_system[0] and "daughter_in_law" in seen_system[0]


async def test_prompt_asks_for_the_shortest_supporting_quote(hi):
    """Whole-clause quotes were the largest variable cost in real Gemma output (Devanagari is token-heavy)."""
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    await ex.extract("x", hi, "w")
    assert "SHORTEST exact quote" in json.loads(seen[0].content)["messages"][0]["content"]


async def test_prompt_says_zero_is_a_value(hi):
    """With short quotes, real Gemma returned null for "শূন্য বাড়ি" (zero houses) until told zero is a value."""
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    await ex.extract("x", hi, "w")
    assert "Zero is a value" in json.loads(seen[0].content)["messages"][0]["content"]


async def test_inflected_terms_are_canonicalised(bn):
    """Real Gemma quoted 'হামের' ("of measles") once evidence quotes got short; it must still be stored as measles."""
    draft = {"village": {"value": None, "evidence": "", "confidence": 0, "unknown": False},
             "households_visited": {"value": None, "evidence": "", "confidence": 0, "unknown": False},
             "entries": [{"type": "vaccine_due", "vaccine": {"value": "হামের", "evidence": "হামের টিকা", "confidence": 0.9},
                          "count": {"value": 2, "evidence": "দুটো বাচ্চার", "confidence": 0.9}},
                         {"type": "sick_referral", "relation": {"value": "মায়ের", "evidence": "রিনার মায়ের", "confidence": 0.9},
                          "referred_to": {"value": "সি এইচ সি-তে", "evidence": "সি এইচ সি-তে", "confidence": 0.9}}]}
    ex, _ = make(lambda r: httpx.Response(200, json=chat_reply(draft)))
    v = await ex.extract("আজ দুটো বাচ্চার হামের টিকা বাকি।", bn, "w")
    assert v.entries[0].vaccine.value == "measles"
    assert v.entries[1].relation.value == "mother" and v.entries[1].referred_to.value == "CHC"


async def test_prompt_tells_gemma_to_score_hedged_values_as_uncertain(hi):
    """Real Gemma scored "शायद बारह घर" (maybe 12) at exactly 0.7, so the < 0.7 rule confirmed a value she was unsure of."""
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    await ex.extract("x", hi, "w")
    system = json.loads(seen[0].content)["messages"][0]["content"]
    assert "confidence below 0.5" in system and "शायद" in system


async def test_named_terms_are_found_inside_a_phrase_but_symptoms_are_kept_whole(bn, hi):
    """Real Gemma returned 'হামের টিকা' ("measles vaccine") as the vaccine value."""
    draft = {"village": {"value": None, "evidence": "", "confidence": 0, "unknown": False},
             "households_visited": {"value": None, "evidence": "", "confidence": 0, "unknown": False},
             "entries": [{"type": "vaccine_due", "vaccine": {"value": "হামের টিকা", "evidence": "হামের টিকা", "confidence": 0.9},
                          "count": {"value": 2, "evidence": "দুটো", "confidence": 0.9}}]}
    ex, _ = make(lambda r: httpx.Response(200, json=chat_reply(draft)))
    assert (await ex.extract("আজ দুটো বাচ্চার হামের টিকা বাকি।", bn, "w")).entries[0].vaccine.value == "measles"
    draft["entries"] = [{"type": "sick_referral", "symptoms": {"value": "बुखार और खांसी", "evidence": "बुखार और खांसी", "confidence": 0.9},
                         "referred_to": {"value": "पास के पी एच सी", "evidence": "पी एच सी भेजा", "confidence": 0.9}}]
    ex, _ = make(lambda r: httpx.Response(200, json=chat_reply(draft)))
    e = (await ex.extract("x", hi, "w")).entries[0]
    assert e.symptoms.value == "बुखार और खांसी" and e.referred_to.value == "PHC"


async def test_an_english_report_can_name_a_brother_or_sister(en):
    ex, seen = make(lambda r: httpx.Response(200, json=chat_reply(DRAFT)))
    await ex.extract("x", en, "w")
    fmt = json.loads(seen[0].content)["format"]
    value = fmt["$defs"]["DraftRelation"]["properties"]["value"]["anyOf"]
    assert {"brother", "sister", "self"} <= set(next(a["enum"] for a in value if "enum" in a))
