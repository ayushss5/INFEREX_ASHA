# Bolo ASHA — Design Spec (approved 2026-11-27)

Voice-first visit recording and illustrative incentive tracking for ASHA workers, with an ANM supervisor review view. Scaler × Wispr Flow hackathon, Round 2 (Healthcare access). Deadline: 2026-11-30, IST.

## Submission requirements
- Public GitHub repo `ayushss5/bolo-asha`, MIT licence (dependencies/assets must permit it; fonts keep their OFL and are listed in NOTICE).
- `docker-compose.yml`; `docker compose up` must show the main screen with **no API keys, no `.env`, and no model download**.
- ≥ ~300 lines of original code; YouTube demo ≤ 3 min; PDF deck (problem/solution, users/reach, dependencies/costs/failure modes, launch plan).
- Hosted demo on Render (free tier, if its current constraints allow), scripted demo mode only; documented as such.

## Scope
- Languages implemented: **Hindi (hi), Bengali (bn), English (en)**. Hindi first. Architecture extensible to all 22 Eighth-Schedule languages via language packs; the other languages are listed as `planned`, never `supported`.
- One core flow, end to end: language select → record/describe visit → transcript → extraction → one-at-a-time spoken clarification → spoken read-back → yes/no/correction → save → incentive update → supervisor review + CSV.

## Modes and providers
Each capability resolves its provider independently; failures fall back per capability and the UI says so.

| Capability | Default (always available) | Optional live | Later (post-hackathon) |
|---|---|---|---|
| STT | ScriptedSTT (clip's known transcript, labelled "scripted") | Sarvam | IndicConformer (hi/bn), faster-whisper (en) |
| Extraction | RuleBased (deterministic, per-language rules) | Ollama (benchmark winner of Qwen3-8B vs Gemma 4 E4B), native on macOS via `host.docker.internal`, thinking off, schema-constrained | — |
| TTS | Prerecorded clips; text always shown | Sarvam | Indic Parler-TTS |

- Default UI banner: **"DEMO MODE — scripted speech and rule-based extraction."**
- Sarvam is never required; when active, UI discloses external audio processing. The judges' demo never depends on paid APIs.
- Speech playback is never required to complete the workflow (text always shown; missing clip = silent).
- Offline = cached app assets + locally queued records. **No offline AI claims.**

## Correctness rules
- Schema-constrained output + server-side Pydantic validation.
- Every extracted field carries transcript `evidence`, validated by the backend; person names must appear in the transcript or are rejected.
- Confidence < 0.7, failed evidence, or a contradiction → `needs_check`. Required fields never default.
- Latest self-correction wins ("दो… नहीं, एक" → 1).
- Corrections are field-level patches, never full regeneration.
- Yes/no matched locally from language config; "yes, but…" is a correction; ambiguous → repeat once; two failed attempts → large choices / number pad (and "don't know", which saves the field as missing and marks the record incomplete).
- No diagnosis fields: store reported symptoms and referral as stated.

## Data
- SQLite via SQLAlchemy 2.0; Pydantic v2 schemas separate from ORM.
- IndexedDB outbox with states LOCAL_DRAFT / PENDING_SYNC / SYNCED / SYNC_FAILED; client UUID; idempotent `PUT /api/visits/{id}`; confirmed records are read-only.
- All demo records `is_synthetic=true` and visibly labelled. Logs contain IDs only, never transcripts/names. Uploaded audio is deleted after transcription.

## Incentives
Illustrative sample rates only, labelled "Illustrative sample rates — not official NHM/government rates". Estimated amounts are distinguished from payments.

## Stack
Vite + React + TypeScript SPA built into static files served by FastAPI (Python 3.12), one container. AudioWorklet → 16 kHz mono WAV in the browser (no FFmpeg). Web Audio level meter drives the Bolo ring.

## Visual identity
Digitised ASHA paper register: paper #FBF6EC, indigo ink #22306B (text/controls), marigold #E8A317 (fills/accents only, never text), one restrained vermilion for "missing". Field states: confirmed = stamp, needs check = pencil tick, missing = blank line. Ruled lines are background rhythm; Indic line-height ≈1.7. Self-hosted OFL fonts covering Devanagari, Bengali, Latin. Mobile-first ASHA UI; separate desktop composition for supervisor. No purple/blue gradients, glassmorphism, glows, or generic SaaS layouts.

## Demo clips
Human-recorded ASHA utterances, minimum Hindi set first (normal visit, self-correction, missing field answer, correction, confirmation); Bengali and English after Hindi works. App prompts prerecorded where practical.
