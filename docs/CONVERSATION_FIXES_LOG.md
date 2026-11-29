# Conversation fixes — experiment and repair log (29 Nov 2026)

Four conversation failures: who the patient is, how long they have been unwell, the referral questions, and short
answers read in the context of the question asked. All names and places below are fictional.

## 1. Reproduction (before), with real Gemma 4

Run through the real API (`TestClient`, throwaway SQLite, `gemma4:latest` on Ollama), typed replies:

| Report | App | Worker | What went wrong |
|---|---|---|---|
| "Someone in the house has a fever." | What is the sick person's name? | "Rahul." | name stored, relation empty |
| | Who is unwell — Rahul, or someone in their family? | "Rahul." | an unnecessary question |
| | Did you refer Rahul? If so, where? | "Rahul." | one question for two facts |
| "Rahul is unwell with a cough. He is 30 years old." | Who is unwell — Rahul, or someone in their family? | "Yes." | "yes" fits neither option: asked again, then the picker |
| "Rahul has had a fever for four days. He is 30 years old." | Who is unwell — Rahul, or someone in their family? | "No, I did not refer him." | the referral answer had nowhere to go |
| "घर में किसी को बुखार है।" | बीमार व्यक्ति का नाम क्या है? → "राहुल।" → बीमार कौन है — राहुल खुद, …? | | same as English |

The duration was never asked in any flow.

## 2. Root causes

1. **A name given in reply to the name question set only `person_name`.** `relation` stayed empty, so the identity
   question followed. Self was accepted only from a self word ("खुद", "himself") or an English pronoun pattern.
2. **A name as the subject of the illness was not accepted** ("Rahul is unwell", "राहुल को बुखार है", "রাহুলের জ্বর").
   An earlier rule (second commit) asked who was ill even then. That rule was reversed here; see section 4.
3. **`duration_days` was not a required field** for an illness (`REQUIRED["sick_referral"]`), so it was never asked.
4. **There was no referral-status field.** The single question "Did you refer X? If so, where?" had nowhere to put a
   "yes", and the destination could not be asked only after a yes.
5. **The schema could not hold "my mother Sita".** `relation` means "the patient's relation to `person_name`", and
   there was no field for the patient's own name when the patient is someone's relative.
6. **Found while testing with real Gemma 4 (section 6):**
   - It wrote a genitive Bengali name in English letters ("রাহুলের" → "Rahul"), and validation rightly removed a name
     that was never said.
   - With a `patient_name` field in its prompt, it confused whose relative is whose:
     - "रमेश जी की पत्नी" became "husband";
     - "গীতার মেয়ের" (Gita's daughter) put the mother's name in `patient_name`.
   - Without that field, it stores "Ramesh ji's son Rahul" as `person_name` Rahul + son, which reads "Rahul's son".

## 3. What changed

### Schema (`backend/app/schemas.py`, `backend/app/knowledge/__init__.py`)

- `Entry.patient_name`: the patient's own name, used only when the patient is someone's relative ("Ramesh ji's son
  Rahul", "my mother Sita"). `relation` keeps its meaning: the patient's relation to `person_name`. When no other
  person is named ("my mother Sita"), the relation is to the person speaking.
- `Entry.referred`: "yes" / "no", added to `CHOICE_FIELDS`. `referred_to` stays the destination; `"No referral"` stays
  its explicit-absence value.
- `RELATIONS` gains `brother` and `sister`.
- `REQUIRED["sick_referral"]` = person_name, relation, symptoms, **duration_days**, **referred**, referred_to,
  age_years. `validate.required_fields(entry)` adjusts this list:
  - `person_name` is not needed when the patient is named with a relation and no one else is named;
  - `referred` is not needed when a destination (or "No referral") is confirmed.
  The same function is now used by `orm.flagged_fields`, `incentives` and the voice API's counts.
- The new fields are appended to `ENTRY_FIELDS`, so existing CSV columns keep their positions. `patient_name` and
  `referred` are appended to the CSV export.

### Deterministic answers (the backend owns the workflow)

`backend/app/api/voice.py` now reads these short answers without calling Gemma. The provider label names which rule
decided each one:

- **The name question** (`identity.name_answer`): "Rahul." / "The patient's name is Rahul." / "उसका नाम राहुल है" /
  "ওর নাম রাহুল" → person_name Rahul, relation **self**. "My son Rahul" / "Rahul, my brother" / "मेरी माँ सीता" /
  "আমার ভাই রাহুল" → patient_name plus that relation; an explicit relation is never replaced by self.
- **The relation question** (`identity.relative_answer`): "His son Amit" / "उनका बेटा अमित" → relation son,
  patient_name Amit.
- **Name corrections** (`identity.name_correction`): "Sorry, I meant Rohit", "Not Priya, Pooja", "माफ़ कीजिए, नाम
  रोहित है", "দুঃখিত, নাম রোহিত". The same patient is renamed and nothing else changes. With two patients the old name
  must be said; "Sorry, I meant X" needs a capitalised name.
- **Duration** (`answers.duration_answer`): "Three days" → 3, "Since yesterday" → 1, "A week" → 7, "कल से" → 1,
  "परसों से" → 2, "গতকাল থেকে" → 1, "3 days ধরে" → 3. Her words are kept as the evidence. "A few days", "two or three
  days", "two months" and "दो-तीन दिन" are not a number of days: the question is asked again.
- **Referral status, then destination** (`answers.referral_answer` / `destination_answer`):
  - "Yes" → "Where did you refer Rahul?";
  - "No, I did not refer him" / "रेफ़र नहीं किया" / "রেফার করিনি" → no + "No referral", and no destination question;
  - "Yes, to the CHC" → both at once;
  - "No, to the CHC" or "I will refer him" → not an answer: the reply goes to Gemma, then validation.
  Facilities from the pack's list are stored as the list spells them ("पी एच सी" → PHC, "The district hospital" →
  District hospital).

### Validation (`backend/app/engine/validate.py`)

- **The patient named as the subject of the illness** is the patient (`identity.named_subject_evidence`):
  - accepted: "Rahul is unwell", "Rahul has had a fever", "राहुल को तीन दिन से बुखार है", "রাহুলের জ্বর";
  - also accepted without punctuation, as IndicConformer gives it;
  - not accepted: "Ramesh ji's son has a fever", "रमेश जी के घर में बुखार है", "রহিমের বাড়িতে কারও জ্বর", or a
    misheard relation word between the name and the illness ("রহিম ভাইয়ের মেজের … জ্বর"). Only a duration or a
    word like "high" may stand between the name and the symptom.
- **Duration** must be what the quote says ("2 weeks" is 14, not 2). A quote that clips "Seven" out of "Seven months",
  or "2" out of "for 2 hours", is not a number of days.
- **`referred` and `referred_to` are settled together.** A confirmed destination means yes; a confirmed no means "No
  referral". If they disagree, the one she changed last wins; if neither was changed after the report, both are asked.
- **A name right after its own relation word is the relative** (`identity.named_as_relative`): "Ramesh ji's son
  Rahul", "रमेश जी के बेटे राहुल". Rahul is moved to `patient_name`, and the read-back says "Rahul (son)", never
  "Rahul's son". "I visited mother Sita. Her son has a fever" keeps Sita as the named person.
- **A name given only as `patient_name`**, with no one else named and no relation, is moved to `person_name`.
- **Self and a different `patient_name`** conflict: both are asked again.

### Questions and read-back (`backend/app/engine/planner.py`, `languages/*/prompts.json`)

| Key | en | hi | bn |
|---|---|---|---|
| `ask.relation` | Is {person_name} the one who is unwell, or someone else in the family? If someone else, how are they related to {person_name}? | क्या बीमार {person_name} खुद हैं, या उनके परिवार का कोई और? कोई और हो, तो {person_name} से उनका क्या रिश्ता है? | অসুস্থ কি {person_name} নিজে, নাকি ওঁর পরিবারের অন্য কেউ? অন্য কেউ হলে, {person_name}-এর সঙ্গে তাঁর সম্পর্ক কী? |
| `ask.duration_days` | For how many days has {who} been unwell? | {who} को बीमार हुए कितने दिन हो गए? | {who} কত দিন ধরে অসুখ? |
| `ask.referred` | Did you refer {who} to a health facility? | क्या आपने {who} को किसी स्वास्थ्य केंद्र या अस्पताल में रेफ़र किया? | {who} ক্ষেত্রে, আপনি কি কোনো স্বাস্থ্যকেন্দ্র বা হাসপাতালে রেফার করেছেন? |
| `ask.referred_to` | Where did you refer {who}? | {who} को कहाँ रेफ़र किया? | {who} ক্ষেত্রে, কোথায় রেফার করেছেন? |
| `readback.no_referral` | You did not refer {who}. | आपने बताया कि {who} को रेफ़र नहीं किया। | আপনি জানিয়েছেন যে {who} ক্ষেত্রে রেফার করা হয়নি। |

- `relation` keeps its existing meaning, so the relation question asks about the named person rather than "the head
  of the household".
- Questions name the patient by their own name ("How old is Priya?").
- The read-back says who they are: "Ramesh ji's son Rahul"; "your mother Sita" only when she said "my"; otherwise
  "Priya (daughter)".
- hi/bn wording is listed for native review in `docs/review/hi.md` and `docs/review/bn.md` (section E).

### Gemma (`backend/app/providers/extract_ollama.py`)

- The extraction schema for sick_referral gains `referred`, constrained to yes/no.
- `patient_name` is not asked of Gemma: the prompt ablation in section 6 shows it makes Gemma misread relations. The
  app sets it from her answers ("My mother Sita", "His son Amit").
- Brother and sister are offered to Gemma only for English reports. In Hindi and Bengali "भाई" / "ভাই" is also an
  honorific, and Gemma read "রহিম ভাই" as "brother". There they come from her answers ("मेरा भाई", "আমার ভাই").
- The name rule now says:
  - the whole name, with its honorific ("Rahul Das", "রহিম ভাই");
  - in the script it was spoken in;
  - without a case ending;
  - never corrected, even if it looks misheard.
  This fixed "রাহুলের" → "Rahul" without making Gemma "correct" the misheard "রহিম ভাইজের" to "রহিম ভাই".
- The prompt explains duration and referral.
- The turn prompt explains the new fields.
- The record summary sent with each turn lists the empty duration and referral fields, so the open question's path
  is in it.

### Frontend (data only, no design change)

- `types.ts`: the two new fields.
- `Register.tsx`:
  - the patient's own name and the referral answer are shown;
  - an empty household name is hidden when the patient is named.
- Supervisor view:
  - labels for the two new fields, and for brother/sister;
  - required-field rules mirroring `required_fields`.
- My Visits search includes the patient's own name.

## 4. Decision reversed (easy to revert)

The second commit's rule "a patient named directly is asked about, not assumed" (`सीता को तीन दिन से बुखार है` → "who is
ill?") is replaced:

- A name that is the grammatical subject of the illness is the patient.
- A name that only identifies a household or a relative still gets the question.

This follows the task's examples: "Rahul has been unwell" → ask the duration; no unnecessary clarification. The rule is
one function, `identity.named_subject_evidence`, called from one line in `validate_visit`; removing that call
restores the old behaviour.

## 5. Tests

Everything below was run in this session, on 29 Nov 2026, before work was stopped at about 02:30 IST. Nothing is
committed.

| Suite | Command (from the folder shown) | Result |
|---|---|---|
| Backend, offline | `backend$ .venv/bin/python -m pytest -p no:cacheprovider` | **781 passed, 74 skipped** (live and Postgres-only tests). After that run, one formatting-only line wrap in `identity.py`; `tests/api tests/engine` re-run: **587 passed**. The full suite was not re-run after the wrap. |
| Frontend | `frontend$ npx tsc --noEmit -p . && npx vitest run && npm run build` | tsc clean, **106 passed** (15 files), build OK |
| Playwright | `frontend$ npx playwright test` | **16 passed** (rule-based extraction, demo seed) |
| Postgres | `scripts/test-postgres.sh` | **27 passed**; RLS and role checks passed |
| Live, real Gemma 4 | `backend$ BOLO_LIVE_OLLAMA=1 .venv/bin/python -m pytest -p no:cacheprovider tests/live/ -rf` | **42 passed, 5 failed** of 47 (run 02:14–02:25). All 28 existing tests in `test_gemma_live.py` passed. The 5 failures are new tests in `test_conversation_live.py`; see below. |

### Live failures (run 02:14–02:25)

Four failures share one cause, defect 1:

- `test_a_a_name_answer_is_the_patient[hi]`
- `test_b_an_explicit_relation_is_kept[hi-मेरी माँ सीता।]`
- `test_i_a_name_correction_renames_the_same_patient[hi]`
- `test_the_whole_visit_is_saved_once_as_read_back[hi]`

The fifth, `test_c_d_e_duration_is_asked_once_and_read_from_a_short_answer`, is a wrong test assumption (defect 2).

### Fixed during the session (live findings, each now covered by a mocked test in `tests/api/test_conversation_fixes.py`)

- Gemma's `patient_name` misuse; reproduced with `benchmark/conversation/ablate.py` and `ablate2.py`:
  - only the `patient_name` prompt lines flipped "रमेश जी की पत्नी" to "husband";
  - `patient_name` was removed from extraction.
- "রহিম ভাই" read as "brother": brother and sister are now offered to extraction only for English.
- Gemma "correcting" the misheard "রহিম ভাইজের", and dropping a surname or honorific: name-rule wording.
- "Ramesh ji's son Rahul" read as "Rahul's son": `identity.named_as_relative`.
- A clipped "Seven" from "Seven months" confirmed as 7 days: duration unit check.
- A referral corrected at the read-back left both fields to be asked again: the newer answer now wins.

Raw outputs: `benchmark/conversation/results/` (`before.txt`; `after*.txt` are the real-Gemma conversation runs;
`live*.txt` are the live pytest runs).

## 6. Day 2 (29 Nov 2026, resumed from the checkpoint)

The checkpoint: the 47-test live suite had finished with 42 passed, 5 failed. Work had stopped on the blocking Hindi
extraction defect.

### Defects fixed

1. **The Hindi report "घर में किसी को बुखार है" lost its illness entry.**
   - Diagnosis, on that report with 3 runs per variant: each prompt addition alone, and each pair, kept the entry
     3 of 3. All three together dropped it 3 of 3.
   - Fix: the prompt's entry-type line no longer lists `referred`; the schema still constrains it. After: 4 of 4
     kept.
   - All the other sensitive reports were unchanged: wife not husband, the hedged count declined, গীতা as the named
     mother, native-script names, the misheard relation left to ask, and the two-patient split.
2. **The live test `test_c_d_e` assumed the duration comes before the symptom.**
   - "Rahul has been unwell" names no problem, so the existing workflow asks "What problem does Rahul have?" first.
   - The test now answers that question, and still asserts that the duration is asked, read from the short answer,
     and not asked again once stated.
3. **The read-back correction "नहीं, घर नौ थे" was intermittently unclear** (the one failure in 46 of 47).
   - Trace: 6 fresh visits, with the prompt and Gemma's raw output recorded; script and output in
     `benchmark/conversation/`.
     - 4 runs: the right op.
     - 1 run: the right op plus every other field restated, quoting words not in the reply. The grounding check
       rejected the whole reply.
     - 1 run: the 9 written to `entries/…/count`. It was refused, giving "unclear".
   - The prompt carried the full record, the read-back text and the earlier messages. The root cause is Gemma's field
     choice, which the output schema permits (every entry offers every field path).
   - Fix, deterministic first (`turn.explicit_numeric_correction`, called from `api/voice.py` before Gemma) for a
     read-back correction of one number:
     - her words name exactly one numeric field ("घर", "houses", "বাড়ি", "उम्र"/"years", "दिन"/"days");
     - she gives exactly one new number: the only one, or with a negation the one that is not the value read back;
     - the field belongs to one patient, or the reply names which.
   - Anything else goes to Gemma, with two guards in `api/voice.py`:
     - ops that only restate the current value are dropped;
     - a number is refused for a field her words do not name.
   - The fresh read-back and the stale-token refusal are the existing confirmation mechanism, unchanged.
4. **Negated or ambiguous counts from Gemma were confirmed:** "घर नौ नहीं थे", "आठ या नौ घर", "Eight or nine houses".
   - `validate._contradicted` now checks counts given in a reply (houses, children, programme numbers) for negation
     and for two numbers, as it already did for age and duration.
   - A reply-initial "no" answers the read-back, and the negation in "आठ नहीं नौ" belongs to the eight. Both matter
     because speech recognition gives no commas.
5. **English speech recognition echoed the vocabulary hint.**
   - A 1 s "Rahul." came back as "ANM, PHC, ORS, IFA, …" at log-probability −0.18, above the −1.0 uncertainty gate.
   - Fix in `asr/english.py`: a transcript made only of three or more vocabulary terms is decoded again without
     hotwords, and is never returned.

### Results

| Check | Result |
|---|---|
| Backend offline (`backend$ .venv/bin/python -m pytest -p no:cacheprovider`) | **829 passed, 74 skipped** |
| ASR sidecar (`uv run --no-project --python asr/.venv/bin/python --with pytest --with httpx python -m pytest asr/tests`) | **84 passed** |
| Playwright, screenshots to a temp dir (`BOLO_SCREEN_DIR=$(mktemp -d) npx playwright test`) | **16 passed** |
| Frontend tsc / vitest / build | not re-run: no frontend change since day 1 (tsc clean, 106 passed, build OK) |
| Postgres (`scripts/test-postgres.sh`) | **not re-run**: Docker Desktop was not running. No database code changed since the day-1 pass (27 passed). |
| Correction reliability, 21 cases, real Gemma (`correction_reliability.py`) | first run **18/21** (before the count-validation fix); after the fix **21/21** |
| The original failing live test, 10 consecutive runs | **10/10 passed** |
| Live suite, 47 tests (`BOLO_LIVE_OLLAMA=1 … tests/live/ -rf`) | **47/47 passed** (9 min 55 s; `benchmark/conversation/results/live6_final_47.txt`) |

**Correction reliability, 21 cases:**
- 17 must be accepted; all were decided without the model:
  - 13 house corrections: 6 Hindi, 3 English and 4 Bengali;
  - 3 age corrections, one each in hi, en and bn;
  - 1 duration correction in hi.
- 4 must be refused: "घर नौ नहीं थे", "आठ या नौ घर", "Eight or nine houses" and "Not nine houses". Each leaves the
  houses unconfirmed and asks again. The first run (after the deterministic mechanism, before the count-validation
  fix) failed the first three; "Not nine houses" was already refused.
- (An earlier version of this log and the day-2 report said "18 accepted, 3 refused". The case list in
  `benchmark/conversation/correction_reliability.py` is 17 + 4.)
- Each accepted correction kept every other field, gave a fresh read-back, and made the old read-back's yes unusable.
- Ten passes in a row do not prove the intermittent fault is gone. They show that its known causes (wrong field,
  restated fields) no longer reach the decision for one-number corrections.

**Audio end-to-end (`e2e_audio.py`):** each line spoken by Indic-TTS, transcribed by the real ASR, run through real
Gemma, confirmed, saved twice and reopened, with the SQLite rows read directly.
- en, hi and bn all passed. Each was created once (the second save created nothing), and the stored payload and
  `visit_entries` row match.
- The English report was typed: the app flagged "has a favor" for review, as its screen would. The English answers
  were spoken as full sentences.

**Latency (`latency_flow.py`, 2 spoken visits per language):**
- Gemma extraction: median 9.5 s.
- Deterministic turns: 20–35 ms. A Gemma turn: 3.7 s.
- ASR: hi 74 ms, bn 160 ms, en 6.4 s. TTS: 363 ms.
- Whole visit after the report: hi 2.3 s, bn 3.0 s, en 47 s.
- Adding `referred` to the extraction schema costs about 0.8 s per extraction (median 11.6 → 12.4 s, `latency.py`).

### Remaining limitations

- **The synthetic English voice can't stand in for a person.** Whisper misheard one-word replies, names and symptom
  words from it ("fever" → "favor", "Rahul." → "Not good.", Rohit → "Roy"). Human English recordings are needed.
- **Bengali, synthetic voice:** "জ্বর" became "জোর", and "তিন দিন" became "দিন দিনে". (The correction "নয় না দশটা বাড়ি"
  goes to Gemma because it holds two numbers and neither is the value on record, not because of the "নয়" homograph below.)
- **The deterministic correction covers one numeric field.** Text fields (village, symptoms, facility) and corrections
  of several fields go to Gemma, then validation.
- **Age and duration corrections with a negation and no punctuation** ("उम्र आठ नहीं नौ साल") stay conservative: they
  are asked again. The count-field refinement was not extended to them.
- **Gemma's output varies from run to run.** Results are samples, not guarantees.

### Deferred (documented, not fixed)

- **A bare Bengali "nine" is classified as "no"** (found 29 Nov while writing `docs/ENGINEERING_CHANGELOG.md`, pre-existing,
  unrelated to this task). `normalize()` turns "নয়" into "9" before matching, and "নয়" is also a Bengali "no" word, so
  `classify_short` returns `"no"` for "নয়", "নয়টা" and "9" (Hindi "नौ" and English "nine" return "unclear"). A bare
  nine in reply to an open number question is then read as "not an answer" and asked again; with a noun or unit
  ("নয়টা বাড়ি", "নয় বছর") it works. Verified at the classifier only; the end-to-end effect is inferred from the code.
  Not fixed (scope freeze). See KI-11.
- English ASR takes about 6 s per line on CPU. This is pre-existing and matches `docs/STT_EVALUATION.md`; latency work
  was out of scope.
- The `visit_entries` table has no `patient_name` / `referred` columns; adding them needs a migration.
- Saved visits without a duration are now flagged as missing it (4 real entries in `backend/bolo-local.db`).
- The day-1 Playwright run overwrote `docs/screens/*.png`; `git restore docs/screens/` brings back the committed ones.
- The hi/bn strings need native review (`docs/review/*.md`, section E).
- The Postgres check is to be re-run with Docker running.

### Files changed on day 2

- `backend/app/providers/extract_ollama.py`
- `backend/app/api/voice.py`
- `backend/app/engine/turn.py`
- `backend/app/engine/validate.py`
- `asr/english.py`
- `asr/tests/test_english.py`
- `backend/tests/api/test_conversation_fixes.py`
- `backend/tests/engine/test_answers.py`
- `backend/tests/live/test_conversation_live.py`
- `backend/tests/live/test_gemma_live.py`: the end-to-end correction step is now the deterministic correction
- `benchmark/conversation/`:
  - `e2e_audio.py`
  - new `latency_flow.py`, `correction_reliability.py`
  - `results/`
- this log

### Severity of what remains (MVP triage)

- **P0 (crash, wrong data saved, wrong patient, bypassed confirmation): none known.** Every save still needs a plain
  yes to the current read-back. A correction makes the old read-back unusable, and validation never confirms a value
  her words do not support.
- **P1:** some questions are still asked twice when a model turn is unclear (it recovers through the repeat, then the
  picker); English one-word answers through the synthetic voice; age and duration corrections with a negation and no
  punctuation are asked again.
- **P2:** ASR mishearings of the synthetic voices (each recovers through the read-back correction or typing);
  English ASR latency; the deferred items above.

