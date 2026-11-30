"""Optional live extraction with a local open-weight model served by Ollama (running natively on the host).

- thinking disabled, temperature 0, output constrained to a JSON schema;
- plain yes / no / don't-know replies are still classified locally (no model call);
- everything the model returns goes through the same server-side validation as rule output.
"""

import asyncio
import json
import time
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic import Field as PField

from app.engine.planner import _question, readback
from app.engine.turn import interpret_turn_rules
from app.lang.normalize import normalize
from app.lang.packs import load_registry
from app.lang.yesno import classify_short
from app.providers.base import ProviderError
from app.providers.registry import current_inference
from app.knowledge import CHOICE_FIELDS
from app.schemas import ENTRY_FIELDS, RELATIONS, SELF, Entry, EntryType, Field, Intent, PatchOp, TurnResult, Visit


# Parsing is lenient (defaults), but the schema sent to the model marks every field as required
# (serialization-mode schema with defaults required): with optional fields, constrained decoding
# takes the shortest path and omits villages, names and evidence.
_STRICT = ConfigDict(json_schema_serialization_defaults_required=True)


class DraftField(BaseModel):
    model_config = _STRICT
    value: str | int | None = None
    evidence: str = ""
    confidence: float = 0.0
    unknown: bool = False   # she explicitly said she does not know this value


class DraftEntry(BaseModel):
    model_config = _STRICT
    type: EntryType
    person_name: DraftField = PField(default_factory=DraftField)
    relation: DraftField = PField(default_factory=DraftField)
    age_years: DraftField = PField(default_factory=DraftField)
    vaccine: DraftField = PField(default_factory=DraftField)
    count: DraftField = PField(default_factory=DraftField)
    symptoms: DraftField = PField(default_factory=DraftField)
    duration_days: DraftField = PField(default_factory=DraftField)
    referred_to: DraftField = PField(default_factory=DraftField)
    pregnancy_month: DraftField = PField(default_factory=DraftField)
    anc_checkups: DraftField = PField(default_factory=DraftField)
    baby_age_days: DraftField = PField(default_factory=DraftField)
    delivery_place: DraftField = PField(default_factory=DraftField)
    breastfeeding: DraftField = PField(default_factory=DraftField)
    child_age_months: DraftField = PField(default_factory=DraftField)
    immunization_up_to_date: DraftField = PField(default_factory=DraftField)
    patient_name: DraftField = PField(default_factory=DraftField)
    referred: DraftField = PField(default_factory=DraftField)


class ExtractionDraft(BaseModel):
    model_config = _STRICT
    village: DraftField = PField(default_factory=DraftField)
    households_visited: DraftField = PField(default_factory=DraftField)
    entries: list[DraftEntry] = []


class DraftOp(BaseModel):
    model_config = _STRICT
    op: Literal["set"] = "set"
    path: str
    value: str | int | None = None
    evidence: str = ""


class TurnDraft(BaseModel):
    model_config = _STRICT
    intent: Intent
    ops: list[DraftOp] = []


EXTRACT_RULES = """You turn an ASHA community health worker's spoken visit report into JSON.
The report is in {language} and may mix in English health words (PHC, vaccine, measles, fever).
Rules:
- Copy people's names and village names exactly as spoken: the whole name, with any honorific she uses ("Rahul Das",
  "Ramesh ji", "রহিম ভাই"). Never translate, correct or invent a name, even one that looks misheard. Keep the script she
  used: never write a Hindi or Bengali name in English letters. Leave out only a case ending: "রাহুলের জ্বর" → "রাহুল",
  "सीता को बुखार" → "सीता".
- person_name is the named person only, without relation words. If the patient is a relative of a named
  person ("Ramesh ji's son", "रेखा की माँ"), person_name is that person ("Ramesh ji", "रेखा") and relation
  is the patient's relation to them (son, mother).
- "evidence" is the SHORTEST exact quote from the report that contains the value, usually 1-4 words
  (e.g. "आठ घर", "दस्त", "সি এইচ সি"). Never quote a whole sentence.
- If the worker corrects herself ("two... no, only one"), use the LAST value she said.
- Anything she did not say: value null, evidence "" (never "N/A" or "unknown"). Do not guess ages, counts or places.
- Zero is a value: "शून्य घर", "শূন্য বাড়ি", "zero houses" means 0, not null. Quote the original words, not the digits.
- If she explicitly says she does not know a value ("पता नहीं", "জানি না", "I don't know"): value null, unknown true,
  evidence = her exact words. Otherwise unknown is false.
- If she gives two different numbers for one thing without correcting herself ("दस-बारह", "seven or eight"), do not
  pick one: give the value you think most likely, quote both numbers as evidence, confidence below 0.5.
- relation is one of: {relations}.
- duration_days: how many days the patient has been unwell, only if she says it ("three days" → 3, "since yesterday"
  → 1, "a week" → 7). Never estimate it from the illness.
- referred: "yes" if she says she referred or sent the patient to a facility, "no" if she says she did not; null if she
  does not say. referred_to: the facility she named, only if she named one.
- Facility names: PHC, CHC, or as spoken. Vaccines in lowercase English (measles, polio, bcg, dpt).
- symptoms: as the worker said them. Never add a diagnosis.
- confidence: 0.0-1.0, how sure you are that the value is what she said. If SHE sounds unsure about it ("शायद",
  "लगभग", "মনে হয়", "ঠিক মনে নেই", "maybe", "about", "I think", "I don't remember exactly"), give confidence below 0.5
  so the app asks her to confirm.
Entry types: vaccine_due (children still due a vaccine: vaccine, count), vaccine_given (vaccine, count),
sick_referral (person_name, relation, age_years, symptoms, duration_days, referred_to), home_visit.
Programme visits, only when she says so: pregnancy (a pregnant woman: pregnancy_month = months pregnant,
anc_checkups = antenatal check-ups so far), newborn (a baby born up to 42 days ago: person_name = the mother,
baby_age_days, delivery_place home or facility, breastfeeding yes or no), child (a routine visit to a young child:
child_age_months, immunization_up_to_date yes or no). On these, symptoms = danger signs or problems exactly as she said
them. When the report is mainly about someone's illness, use sick_referral instead. Never fill a field she did not
state: "five months pregnant" gives pregnancy_month, not anc_checkups."""

ENGLISH_HOME_VISITS = """
Use households_visited for stated house or household counts. A patient count or a visit count is a separate fact.
Never generate one entry per house or per visit count. For a count-only report, return entries: [].
A home_visit entry needs a specifically named person with quoted evidence. Repeated mentions alone add no entries."""

ENGLISH_PATIENT_CONTEXT = """
Use sick_referral for a reported illness or symptom even if no referral was mentioned.
Leave referred_to empty when no referral destination was stated. An absent fact is not an explicit unknown.
For relation, self means the named person is the patient. Use self when the words explicitly establish this,
for example an unambiguous pronoun referring back to the only named person in the illness statement.
Quote enough exact original words to support this link, including the name and illness clause when needed.
When the worker names a contact and describes that person's mother, use mother, with the contact as person_name.
If someone in the household is ill and the person is ambiguous, leave relation null. Never guess identity."""

TURN_RULES = """You update an ASHA visit record from the worker's latest reply, in {language}.
Current record (field path = current value):
{record}
The app was expecting {expecting}.
Question the worker is responding to: {question}
Earlier worker messages (reference context only): {history}
Return intent and the field changes she asked for:
- answer: she answered the open question → one "set" on that path.
- correct: she changed one or more fields → "set" ops with the exact paths above.
- confirm / deny: plain yes / no with nothing to change.
- dont_know: she does not know the answer.
- unclear: you cannot tell. Never guess.
relation (who the sick person is to the named person) is one of: self (the named person is the patient), son,
daughter, wife, husband, mother, father, grandson, granddaughter, daughter_in_law, brother, sister.
patient_name is the patient's own name when the patient is a relative of person_name ("his son Amit" → relation son,
patient_name Amit). duration_days is a number of days ("since yesterday" = 1, "a week" = 7). referred is yes or no:
whether she referred the patient; referred_to is the facility, only when she names one.
Interpret short answers in light of the open question. Resolve pronouns only when there is one clear referent.
Leave unmentioned fields intact. If an answer might name a different person, leave relation unresolved.
Numbers as integers. Quote the exact words from the latest reply that support the new value.
For a correction like "22, not 20", quote the replacement, excluding the rejected old value."""


def _language_name(code: str) -> str:
    return next((lang.name_en for lang in load_registry() if lang.code == code), code)


def extraction_instructions(code: str) -> str:
    english = code == "en"
    instructions = EXTRACT_RULES.format(language=_language_name(code), relations=", ".join(_report_relations(english)))
    return instructions + ENGLISH_HOME_VISITS + ENGLISH_PATIENT_CONTEXT if english else instructions


# small models often write a placeholder instead of null; none of these is something the worker said
PLACEHOLDERS = {"", "n/a", "na", "none", "null", "unknown", "not mentioned", "not specified", "-", "?"}


def _to_field(d: DraftField | None) -> Field:
    if d is None or d.value is None or (isinstance(d.value, str) and d.value.strip().casefold() in PLACEHOLDERS):
        if d is not None and d.unknown and d.evidence:
            return Field(evidence=d.evidence, source="said_unknown")   # checked against her words by validate_visit
        return Field()
    return Field(value=d.value, evidence=d.evidence, confidence=d.confidence, source="extracted")


def _record_summary(visit: Visit) -> str:
    lines = [f"- village = {visit.village.value}", f"- households_visited = {visit.households_visited.value}"]
    for e in visit.entries:
        for f in ENTRY_FIELDS:
            val = getattr(e, f).value
            # empty fields Gemma may be asked about are listed too, so the open question's path is in the record
            sick_fields = ("relation", "duration_days", "referred", "referred_to")
            if val is not None or f in ("age_years", "person_name") or (f in sick_fields and e.type == "sick_referral"):
                lines.append(f"- entries/{e.id}/{f} ({e.type}) = {val}")
    return "\n".join(lines)


def _with_digits(text: str, pack) -> str:
    """The report, plus the same report with number words as digits (the pack's deterministic normaliser).

    Gemma 4 read Bengali classifier numbers ("নয়টা", "আটটা") as 1; with the digit form beside it, it reads them
    correctly. Evidence must still quote the original, which validation checks."""
    return (f"{text}\n\n(The same words with numbers written as digits, for reference only; quote evidence from the "
            f"text above: {normalize(text, pack)})")


def _turn_context(visit: Visit, utterance: str, expecting: dict, pack) -> tuple[str, str]:
    """Reconstruct the question from server-owned templates and cap prior utterance context."""
    previous = visit.transcript
    if previous and previous[-1] == utterance:
        previous = previous[:-1]
    if len(previous) > 3:
        previous = [previous[0], *previous[-2:]]
    history = json.dumps([message[:800] for message in previous], ensure_ascii=False)

    kind = expecting.get("kind")
    path = expecting.get("path", "")
    if kind == "answer" and path in _valid_paths(visit) and f"ask.{path.split('/')[-1]}" in pack.prompts:
        question = _question(visit, path, pack)
    elif kind == "confirm":
        question = f"{readback(visit, pack)} {pack.prompts['readback.question']}"
    elif kind == "correction":
        question = pack.prompts["ask_correction"]
    else:
        question = ""
    return json.dumps(question, ensure_ascii=False), history


def _valid_paths(visit: Visit) -> list[str]:
    return ["village", "households_visited"] + [f"entries/{e.id}/{f}" for e in visit.entries for f in ENTRY_FIELDS]


# Fields each entry type can carry. Listing only these (instead of all eight on every entry) cut real Gemma output by
# 15–29 % with no accuracy loss. Every listed field stays a required, non-nullable object: when fields could be null,
# Gemma returned null for everything.
TYPE_FIELDS = {
    # patient_name is not asked of Gemma: with it in the prompt, Gemma 4 read "रमेश जी की पत्नी" as "husband" and put
    # "গীতা" of "গীতার মেয়ের" (Gita's daughter) in it. The app sets it from her answers ("My mother Sita") instead.
    # referred is in the schema but not in the prompt's entry-type line: with it listed there too, Gemma 4 dropped the
    # illness entry of "घर में किसी को बुखार है" (0 of 4 runs; 4 of 4 without it)
    "sick_referral": ["person_name", "relation", "age_years", "symptoms", "duration_days", "referred", "referred_to"],
    "vaccine_due": ["vaccine", "count", "person_name", "age_years"],
    "vaccine_given": ["vaccine", "count", "person_name", "age_years"],
    "home_visit": ["person_name", "relation"],
    "pregnancy": ["person_name", "relation", "age_years", "pregnancy_month", "anc_checkups", "symptoms", "referred_to"],
    "newborn": ["person_name", "baby_age_days", "delivery_place", "breastfeeding", "symptoms", "referred_to"],
    "child": ["person_name", "relation", "child_age_months", "immunization_up_to_date", "symptoms", "referred_to"],
}


def _report_relations(english: bool) -> list[str]:
    """Relations Gemma may give from a report. Brother and sister only in English: in Hindi and Bengali "भाई" / "ভাই"
    is also an honorific ("রহিম ভাই"), and Gemma 4 read it as "brother". There they come from her answers instead
    ("मेरा भाई", "আমার ভাই"), which the app reads itself."""
    return list(RELATIONS) if english else [r for r in RELATIONS if r not in ("brother", "sister")]


def _extraction_schema(*, allow_self: bool = False) -> dict:
    schema = ExtractionDraft.model_json_schema(mode="serialization")
    field = {"$ref": "#/$defs/DraftField"}
    # relation can only be one of the relations the app records (or null): Gemma once answered "nephew"
    relation = json.loads(json.dumps(schema["$defs"]["DraftField"]))
    allowed_relations = [*_report_relations(allow_self), SELF] if allow_self else _report_relations(False)
    relation["properties"]["value"] = {"anyOf": [{"type": "string", "enum": allowed_relations}, {"type": "null"}], "title": "Value"}
    schema["$defs"]["DraftRelation"] = relation
    refs = {"relation": {"$ref": "#/$defs/DraftRelation"}}
    for name, codes in CHOICE_FIELDS.items():   # a fixed-answer field can only take one of its answers (or null)
        choice = json.loads(json.dumps(schema["$defs"]["DraftField"]))
        choice["properties"]["value"] = {"anyOf": [{"type": "string", "enum": list(codes)}, {"type": "null"}], "title": "Value"}
        schema["$defs"][f"Draft_{name}"] = choice
        refs[name] = {"$ref": f"#/$defs/Draft_{name}"}
    schema["properties"]["entries"]["items"] = {"anyOf": [
        {"type": "object", "required": ["type", *fs], "properties": {
            "type": {"const": t}, **{f: refs.get(f, field) for f in fs}}}
        for t, fs in TYPE_FIELDS.items()]}
    return schema


def _turn_schema(visit: Visit) -> dict:
    """The turn schema, with op paths limited to this visit's real fields (Gemma once copied display brackets)."""
    schema = TurnDraft.model_json_schema(mode="serialization")
    schema["$defs"]["DraftOp"]["properties"]["path"] = {"title": "Path", "type": "string", "enum": _valid_paths(visit)}
    return schema


CANONICAL_FIELDS = {"referred_to", "vaccine", "symptoms"}
NAMED_FIELDS = {"referred_to", "vaccine"}


def _candidates(value: str, pack) -> list[str]:
    """The normalised value, and the same with a case ending removed ("হামের" → "হাম" → measles, "সি এইচ সি-তে" → CHC)."""
    n = normalize(value, pack)
    out, tokens = [n], n.split()
    endings = sorted({normalize(e, pack) for e in pack.lexicon.case_suffixes if normalize(e, pack)}, key=len, reverse=True)
    if len(tokens) > 1 and tokens[-1] in endings:
        out.append(" ".join(tokens[:-1]))
    for ending in endings:
        if tokens and tokens[-1].endswith(ending) and len(tokens[-1]) > len(ending):
            out.append(normalize(" ".join(tokens[:-1] + [tokens[-1][: -len(ending)]]), pack))
    return out


def _canonicalise(visit: Visit, pack) -> Visit:
    """Map model spellings to the pack's canonical terms ("पी एच सी" → PHC, "खसरे" → measles, "माँ" → mother),
    also when the model quoted the inflected form ("হামের", "মায়ের")."""
    terms = set(pack.lexicon.term_variants.values())
    relations = {normalize(k, pack): v for k, v in pack.lexicon.relations.items()}
    relations.update({v: v for v in pack.lexicon.relations.values()})
    for entry in visit.entries:
        for name in CANONICAL_FIELDS:
            fld = getattr(entry, name)
            if isinstance(fld.value, str):
                fld.value = next((c for c in _candidates(fld.value, pack) if c in terms), fld.value)
            # a named thing inside a phrase ("হামের টিকা" → measles); never for symptoms, which are kept as she said them
            if name in NAMED_FIELDS and isinstance(fld.value, str) and fld.value not in terms:
                found = {c for word in normalize(fld.value, pack).split() for c in _candidates(word, pack) if c in terms}
                if len(found) == 1:
                    fld.value = found.pop()
        rel = entry.relation
        if isinstance(rel.value, str):
            rel.value = next((relations[c] for c in _candidates(rel.value, pack) if c in relations), rel.value)
    return visit


def visit_from_draft(draft: ExtractionDraft, pack, worker_id: str) -> Visit:
    visit = Visit(worker_id=worker_id, language=pack.code, village=_to_field(draft.village),
                  households_visited=_to_field(draft.households_visited))
    for entry in draft.entries:
        visit.entries.append(Entry(type=entry.type, **{name: _to_field(getattr(entry, name)) for name in ENTRY_FIELDS}))
    return _canonicalise(visit, pack)


def turn_from_draft(draft: TurnDraft, expecting: dict) -> TurnResult:
    ops = [PatchOp(op="set", path=o.path.strip().strip("[]").strip(), value=o.value, evidence=o.evidence or None)
           for o in draft.ops]
    intent = draft.intent
    # Models tend to label an answer to the open question as a correction.
    if expecting.get("kind") == "answer" and ops and all(op.path == expecting.get("path") for op in ops):
        intent = "answer"
    return TurnResult(intent=intent, ops=ops)


PROBE_TIMEOUT_S = 2.0
PROBE_CACHE_OK_S = 30.0
PROBE_CACHE_FAIL_S = 5.0
KEEP_ALIVE = "30m"  # keep the model in memory between visits (Ollama's default unloads after 5 minutes)


class OllamaExtractor:
    live = True

    def __init__(self, url: str, model: str, transport: httpx.AsyncBaseTransport | None = None, keep_alive: str = KEEP_ALIVE,
                 api_key: str | None = None):
        self.url, self.model, self.transport, self.keep_alive = url.rstrip("/"), model, transport, keep_alive
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.name = f"ollama:{model}"
        self._available: tuple[float, bool] = (0.0, False)
        self.warm_up_task: asyncio.Task | None = None

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.url, timeout=timeout, transport=self.transport, headers=self.headers)

    async def available(self) -> bool:
        checked, ok = self._available
        # success is cached for 30 s; a failure only for 5 s, so one network blip does not route visits to rules for long
        if time.monotonic() - checked < (PROBE_CACHE_OK_S if ok else PROBE_CACHE_FAIL_S):
            return ok
        try:
            async with self._client(PROBE_TIMEOUT_S) as c:
                tags = (await c.get("/api/tags")).json()
            ok = any(m.get("name") == self.model or m.get("model") == self.model for m in tags.get("models", []))
        except Exception:
            ok = False
        self._available = (time.monotonic(), ok)
        if ok and self.warm_up_task is None:
            # load the model now, so the worker's first visit is not the one that pays the load time
            self.warm_up_task = asyncio.create_task(self._warm_up())
        return ok

    async def status(self) -> dict:
        """Health of the live extraction provider, in plain words (no secrets; the base URL is local)."""
        out = {"provider": "ollama", "enabled": True, "base_url": self.url, "model": self.model, "reachable": False,
               "model_installed": False, "loaded": False, "installed_gemma_models": [], "live": False, "detail": None}
        try:
            async with self._client(2.0) as c:
                tags = await c.get("/api/tags")
                if tags.status_code in (401, 403):   # a proxy or hosted Ollama refused our key: say so, not "not installed"
                    out["detail"] = f"Ollama at {self.url} refused the request (HTTP {tags.status_code}): check OLLAMA_API_KEY"
                    return out
                installed = [m.get("name") for m in tags.json().get("models", [])]
                running = [m.get("name") for m in (await c.get("/api/ps")).json().get("models", [])]
        except Exception:
            out["detail"] = f"Ollama is not reachable at {self.url}"
            return out
        gemmas = [n for n in installed if n and n.startswith("gemma")]
        out.update(reachable=True, model_installed=self.model in installed, loaded=self.model in running,
                   installed_gemma_models=gemmas)
        out["live"] = out["model_installed"]
        if not out["model_installed"]:
            out["detail"] = f"model {self.model} is not installed in Ollama (installed Gemma models: {', '.join(gemmas) or 'none'})"
        return out

    async def _warm_up(self) -> None:
        try:
            async with self._client(120.0) as c:
                await c.post("/api/generate", json={"model": self.model, "keep_alive": self.keep_alive})
        except Exception:
            pass  # best effort: a cold first request still falls back to rules with a visible notice

    async def _chat(self, system: str, user: str, schema: type[BaseModel], json_schema: dict | None = None):
        body = {"model": self.model, "stream": False, "think": False, "keep_alive": self.keep_alive,
                "format": json_schema or schema.model_json_schema(mode="serialization"),
                "options": {"temperature": 0}, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        try:
            # generous transport limit; the app's policy timeout is GEMMA_TIMEOUT_S, applied by the provider registry
            rec = current_inference.get()
            if rec:
                rec.request_sent = True
            async with self._client(180.0) as c:
                res = await c.post("/api/chat", json=body)
            if rec:
                rec.reached_ollama = True
            res.raise_for_status()
            data = res.json()
            content = data["message"]["content"]
            if rec:
                rec.inference_completed = True
                rec.model_duration_ms = int(data["total_duration"] / 1_000_000) if data.get("total_duration") else None
            try:
                parsed = schema.model_validate(json.loads(content))
            except (ValueError, ValidationError):
                if rec:
                    rec.schema_validation = "invalid"
                raise
            if rec:
                rec.schema_validation = "ok"
                rec.engine = "gemma" if self.model.startswith("gemma") else "ollama-model"
            return parsed
        except (httpx.HTTPError, KeyError, ValueError, ValidationError) as exc:
            raise ProviderError(f"ollama: {type(exc).__name__}") from exc

    async def extract(self, transcript: str, pack, worker_id: str) -> Visit:
        draft = await self._chat(extraction_instructions(pack.code), _with_digits(transcript, pack),
                                 ExtractionDraft, json_schema=_extraction_schema(allow_self=pack.code == "en"))
        return visit_from_draft(draft, pack, worker_id)

    async def interpret(self, visit: Visit, utterance: str, expecting: dict, pack) -> TurnResult:
        if classify_short(utterance, pack) in {"yes", "no", "dont_know"}:
            if rec := current_inference.get():
                rec.engine = "deterministic-yes-no"   # decided locally; Gemma is not called and not credited
            return interpret_turn_rules(visit, utterance, expecting, pack)
        question, history = _turn_context(visit, utterance, expecting, pack)
        system = TURN_RULES.format(language=_language_name(pack.code), record=_record_summary(visit),
                                   expecting=json.dumps(expecting), question=question, history=history)
        draft = await self._chat(system, _with_digits(utterance, pack), TurnDraft, json_schema=_turn_schema(visit))
        return turn_from_draft(draft, expecting)
