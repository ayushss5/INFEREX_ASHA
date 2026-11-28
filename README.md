# Bolo ASHA — बोलो आशा · বলো আশা

**An ASHA worker records a household visit by speaking, in her own language.** Bolo ASHA turns what she says into a structured visit record. It asks one short question at a time for anything missing or unclear, reads the record back for a yes or no, and saves it. It also shows an *illustrative* incentive estimate, and gives the ANM supervisor a desktop review with CSV export.

Hackathon prototype — Scaler × Wispr Flow, Round 2 (Healthcare access). One core flow, end to end.

> **Everything in this repository is synthetic demo data.** Incentive amounts use illustrative sample rates — **not official NHM/government rates**.

## Run it

```bash
docker compose up --build
```

Open **http://localhost:8080** for the ASHA worker app. The ANM supervisor view is at **http://localhost:8080/supervisor**.

No API keys, no `.env` file and no model downloads are needed. Without Ollama the app starts in **scripted demo mode** on local SQLite. If Ollama is running on the host with Gemma 4 installed, the same command uses it automatically (see below). Requires Docker Compose v2.24 or later.

## What works, and how

| Capability | Default (no keys, nothing installed) | Live (optional) |
|---|---|---|
| Speech in | **Scripted**: tap a sample line (labelled "scripted"), or type | Microphone → **AI4Bharat IndicConformer** sidecar (`asr/`), Hindi and Bengali |
| Understanding | **Rule-based extraction** (deterministic, per-language rules) | **Gemma 4** running locally through Ollama, used automatically when present |
| Storage | Local SQLite in a Docker volume | **Supabase / PostgreSQL** via `DATABASE_URL` |
| Clarifying questions, read-back, yes/no, corrections, confirmation | Real, in all modes | same |
| Offline queue and sync, incentives, supervisor review, CSV | Real, in all modes | same |

The banner always shows which mode is active (`DEMO MODE — scripted speech and rule-based extraction.`). In live mode, each component shows its own status. If a live component fails, that step falls back to the demo component and the screen says so in the worker's language. If the database is unreachable at startup, the app keeps running on local SQLite and both screens say so; it never claims Supabase while on the fallback.

With live speech, a silent or unusable recording is refused rather than transcribed, and she is asked to record again. If the speech service itself fails, the screen says so in her language and offers typing; the app checks again every 15 seconds and brings the microphone back when the service returns. Each transcript line is labelled spoken, typed or scripted, and the label is kept with the visit.

### The flow

1. Choose a language. Refreshing returns to language selection and starts a fresh worker session.
2. Press **Bolo**, then describe the visit. In demo mode, tap a scripted sample line or type it; with live speech, speak. Example: *"आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा। दो बच्चों का measles का टीका बाकी है, नहीं, सिर्फ एक का।"*
3. The register fills in. The self-correction "two… no, only one" gives **1**, names are kept verbatim, and code-mixed terms (PHC, measles) are understood.
4. Anything missing or unclear is asked for one question at a time (*"रमेश जी के बेटे की उम्र कितनी है?"*). After two unclear answers, a number pad or large choices appear, with a "don't know" option.
   - **Who is sick is asked, never assumed.** *"सीता को बुखार है"* may be about Sita or someone in her family, so the app asks *"बीमार कौन है — सीता खुद, या उनके परिवार में कोई और?"*. A relation the app does not record, or one guessed from a misheard word, is asked about the same way. If she does not know, nothing more is asked about the patient; the record is saved incomplete and flagged for the supervisor.
   - **An unsure answer is not taken as fact.** *"शायद सात साल"*, *"মনে হয় সাত বছর"* or *"about 7"* stays "check this", and the app asks again: *"ठीक-ठीक बताइए — … पक्का न पता हो तो 'पता नहीं' कहिए।"* Words such as *करीब* or *about* count only right before a number (*"PHC के करीब"* is not unsure).
5. The app reads the record back. Only a plain "yes" saves it. "No" or "yes, but…" asks what to change, patches only that field and reads the record back again. Nothing is saved without a confirmation: the server signs each read-back and the confirmation, and refuses a save that lacks that signature or changed afterwards.
6. Saved: the record stamp lands, the illustrative incentive ledger updates, and the record appears in the supervisor view.

## Enabling the live components (optional)

Copy `.env.example` to `.env` and set only what you need. `.env` is never committed.

**Gemma 4 extraction.** Install [Ollama](https://ollama.com) **natively on the host** (Docker on macOS has no GPU access) and `ollama pull gemma4`. Nothing else is needed: `docker compose up` points the backend at `http://host.docker.internal:11434`, a native run at `http://localhost:11434`. The browser never talks to Ollama, and Ollama stays bound to the host's loopback. The app loads the model when it first finds Ollama and keeps it loaded for `GEMMA_KEEP_ALIVE` (30 min).

Check it with `curl localhost:8080/api/health/extraction`: it reports whether Ollama is reachable, whether `GEMMA_MODEL` is installed and loaded, and why not. The worker's screen shows "Extraction: live · ollama:gemma4:latest", or the demo banner.

Measured on a 16 GB MacBook Air: Gemma 4 (8B, Q4_K_M) uses about 3.9 GB, fully on the GPU; the app container about 65 MB. A visit's first extraction takes about 6–12 s (median 8 s), each later answer or correction about 2 s, and a cold model load about 3 s. Ollama serves one request at a time: three simultaneous visits finished in 9, 17 and 26 s, all within the 30 s limit; a fourth would fall back to rules, with the notice. Loading a second model at the same time (e.g. while benchmarking) is what pushed this machine into memory pressure. Lower `GEMMA_KEEP_ALIVE` if memory is tight.

**AI4Bharat speech recognition.** See [`asr/README.md`](asr/README.md). You accept the model's terms on Hugging Face, put `HF_TOKEN` in `.env`, run the sidecar natively (about 2.4 GB download), and set `ASR_URL=http://host.docker.internal:8765`. The microphone then appears for Hindi and Bengali. English keeps scripted and typed input, because IndicConformer does not cover English.

**Supabase.** See [`supabase/README.md`](supabase/README.md). Apply `supabase/migrations/20261127000000_init.sql`, then set `DATABASE_URL` to the project's Postgres connection string. Row-level security is enabled with no public policies, so the Supabase API keys cannot read the tables; only the server's own connection can.

### Where visits and the signing key are kept

A save needs the server's signature on the confirmation, so the signing key must outlive the app process just like the visits do. Neither the key nor `CONFIRMATION_SECRET` is ever committed (`bolo-confirmation.key` is git- and Docker-ignored).

- **Docker Compose:** the `bolo-data` volume holds `bolo.db` and `bolo-confirmation.key` (created on first start, owner-only). Both survive restarts, `docker compose down` and rebuilds, and every container using the volume shares the key. `docker compose down -v` deletes both.
- **Render (`render.yaml`):** a 1 GB disk at `/data` keeps the database, and Render generates `CONFIRMATION_SECRET` once and keeps it. Disks need a paid instance type, so the blueprint uses `0.5c-512mb`. On the free plan (no disk), visits reset on every restart; the generated secret still keeps confirmations valid.
- **Supabase / PostgreSQL:** set `CONFIRMATION_SECRET` to the same value for every app process and host. Without it the key file goes to `DATA_DIR` (the volume in Docker); with no such folder the key lasts only for that process, and the log says so.

## What has been verified

| Check | Result |
|---|---|
| `docker compose up --build` | The image holds exactly the working tree's app files and no signing key. Healthy; all 15 browser tests pass against the container (demo mode, fresh volume); no names in its logs |
| Saved visits and confirmations in Docker | A visit confirmed before `docker compose restart`, or before `down` and `up` (a new container), is saved afterwards. Saving it twice stores it once. A read-back from before a correction no longer confirms. A change after confirmation, or a stamp made by the client, is refused (422). Two containers on one volume accept each other's confirmations. With PostgreSQL, the key stays on the volume. With a generated `CONFIRMATION_SECRET` and a disk (as on Render), a confirmation survives a redeploy, and a different secret is refused |
| Gemma 4 live, from inside the container | Hindi and Bengali visits through Gemma 4: extraction, the who-is-sick question, an unsure answer asked again, a correction, confirmation and save. "Don't know who is sick" saves an incomplete record, flagged for the supervisor. Real-model tests (`backend/tests/live`, 20) pass |
| Extraction accuracy | Gemma 4: all fields correct on 15 hand-written Hindi/Bengali/English cases, 0 invented values confirmed, ~8 s median per visit ([benchmark](benchmark/RESULTS.md); a small set; same result on the current code) |
| Gemma as the decision engine | 20 real-model tests through FastAPI: complete, missing, ambiguous and stated-unknown information, corrections, who is sick, unsure answers, both languages. Every step returns and logs an inference record (engine, model reached, schema validation, fallback) — a plain yes/no is labelled `deterministic-yes-no`, never Gemma |
| PostgreSQL | 27 Postgres tests and the migration against Postgres 16 in Docker; RLS on all tables; anon/authenticated roles denied; container saves a visit and its entries; unreachable database → reported fallback |
| AI4Bharat IndicConformer | The real model (CTC, host CPU), from the app and from the container. Hindi and Bengali sentences in synthetic voices are transcribed in 0.4–0.9 s once warm, and whole spoken visits in both languages reach a save. Silence is refused (422). A misheard relation ("রহিম ভাইয়ের মেয়ের" → "রহিম ভাইজের মেজের") is asked about, not guessed. 74 sidecar tests run with the model replaced by a fake |
| **Not yet verified** | ASHA workers' own voices and field noise (synthetic voices only); a Render deployment (the blueprint has not been deployed); a real Supabase project; native-speaker review of Hindi and Bengali wording |

## Languages

| Language | Status |
|---|---|
| Hindi | Demo flow working end to end; live Gemma 4 and live speech verified (synthetic voices); copy awaiting native-speaker review |
| Bengali | Demo flow working end to end; live Gemma 4 and live speech verified (synthetic voices); copy awaiting native-speaker review |
| English | Demo flow working end to end; live Gemma 4 verified; no live speech (not covered by IndicConformer) |
| The other 20 scheduled languages | **Planned**: listed in the registry, not supported |

Each language is a folder in `languages/<code>/`: UI strings, spoken prompts, yes/no and number vocabulary, rules, and test cases. The engine has no language-specific code. A pack is marked `verified` only after native-speaker review.

## How it is built

```
Browser (Vite + React + TS PWA) ──► FastAPI (one container) ──► SQLite (default) or Supabase / PostgreSQL
  conversation state, IndexedDB outbox      normalise → extract → validate → plan next question
  WAV recorder (16 kHz), level-driven ring  providers: speech in | extraction | speech out (demo + live)
                                                 │                  │
                                    asr/ sidecar (host)     Ollama + Gemma 4 (host)
```

- **The server never trusts a model blindly.** Each extracted value must be supported by an exact quote from what the worker said. Names never said are removed, placeholders such as "N/A" count as not said, and low confidence, out-of-range numbers or contradictions mark a field "check this". So do the language's words for sounding unsure, whatever the model's confidence. A relation must be one the app records and must appear in the quote. Required fields never default.
- **The next question is chosen by rules, not by the model**, and corrections are field-level patches with a visible history.
- **Offline** means the app shell opens offline and confirmed visits queue in IndexedDB, then sync idempotently by UUID. Speech and understanding need the server; **no offline AI is claimed**.

## Configuration (all optional)

| Variable | Default | Purpose |
|---|---|---|
| `GEMMA_ENABLED` | `true` | `false` = never call Ollama (rule-based extraction only) |
| `OLLAMA_BASE_URL` | `http://localhost:11434` natively; `http://host.docker.internal:11434` in `docker compose` | Where the backend finds Ollama (old name `OLLAMA_URL` also works) |
| `GEMMA_MODEL` | `gemma4:latest` | Must match `ollama list`; chosen by [benchmark](benchmark/RESULTS.md) (old name `OLLAMA_MODEL` also works) |
| `GEMMA_TIMEOUT_S` | `30` | After this a Gemma step falls back to rules, with a notice (the browser waits 45 s) |
| `GEMMA_KEEP_ALIVE` | `30m` | How long Ollama keeps the model in memory after the last request |
| `EXTRACTION_PROVIDER` | `auto` | `auto` uses Gemma if reachable, else rules · `rules` · `ollama` |
| `ASR_URL` | unset | AI4Bharat sidecar, e.g. `http://host.docker.internal:8765` |
| `ASR_TIMEOUT_S` | `45` | Speech recognition timeout (below the browser's 60 s limit) |
| `HF_TOKEN` | unset | Read only by the `asr/` sidecar, to download the gated model |
| `DATABASE_URL` | `sqlite:////data/bolo.db` | SQLite file (Docker volume `bolo-data`), or a Supabase/Postgres connection string |
| `CONFIRMATION_SECRET` | unset | Signs every read-back and confirmation; a save needs the signature. Unset: a key file `bolo-confirmation.key` beside the SQLite database, or in `DATA_DIR`. Set one long random value (the same everywhere) for PostgreSQL on several hosts, or wherever there is no persistent volume |
| `DATA_DIR` | `/data` | Persistent folder for that key file when the database is not a local SQLite file |
| `DEMO_SEED` | `true` | Seed clearly labelled synthetic visits on first start (the three demo workers always exist) |
| `SARVAM_API_KEY` | unset | Not used in this build |

## Dependencies, costs, failure modes

| Dependency | Licence / cost | If it fails |
|---|---|---|
| FastAPI, SQLAlchemy, Pydantic, httpx, uvicorn | MIT / BSD, free | — |
| psycopg (PostgreSQL driver) | LGPL-3.0, used unmodified; free | — |
| React, Vite, idb, Workbox | MIT, free | — |
| Anek Devanagari / Bangla / Latin fonts | OFL-1.1, free, self-hosted | System fonts |
| Gemma 4 via Ollama *(optional)* | Apache-2.0 open weights; runs on the host, no per-request fee; ~4.2 GB memory | Timeout or error → rule-based extraction, with a visible notice |
| AI4Bharat IndicConformer *(optional)* | MIT; ~2.4 GB, runs on the host's CPU; free Hugging Face account | Microphone hidden; scripted and typed input remain |
| Supabase *(optional)* | Free tier available | Unreachable at startup → local SQLite fallback, shown on both screens; write errors → 503 and the visit stays queued |
| Render *(hosted demo, `render.yaml`)* | Smallest paid instance type (`0.5c-512mb`) plus a 1 GB disk; the free plan has no disk | Visits and confirmations survive restarts and redeploys; one instance; a few seconds of downtime per deploy |

See `NOTICE` for third-party licences.

## Privacy and safety

- Demo data only. Every seeded record is `is_synthetic` and labelled "Demo data".
- Logs carry record IDs, never transcripts, names or database passwords. Speech URLs carry a hash, not text.
- Uploaded audio is processed in memory and not stored. With the sidecar, audio goes to your own machine only.
- No diagnosis fields. Symptoms and referrals are stored as the worker said them.
- No regulatory compliance is claimed. This is a prototype.

## Development

```bash
# backend (Python 3.12)
cd backend && uv venv .venv --python 3.12 && uv pip install -r requirements-dev.txt --python .venv/bin/python
.venv/bin/pytest                                   # Postgres tests skip unless TEST_DATABASE_URL is set
scripts/test-postgres.sh                           # runs them against Postgres 16 in Docker
# speech sidecar tests (no model download)
cd asr && python -m pytest
# frontend (Node 22+)
cd frontend && npm ci && npm test
npx playwright install chromium && npx playwright test   # Hindi/Bengali/English flows, supervisor, offline, accessibility
# real Gemma 4 inference through the FastAPI app (needs Ollama + gemma4 running; skipped otherwise)
BOLO_LIVE_OLLAMA=1 backend/.venv/bin/pytest backend/tests/live -v
# extraction benchmark
backend/.venv/bin/python benchmark/run.py --provider rules --provider ollama:gemma4:latest
```

## Limitations

- In the default demo, speech is scripted, and the rule-based extractor handles the scripted scenarios and close paraphrases only. A sentence it does not recognise is left out of the record; the read-back shows what was kept.
- Live speech was tested with synthetic voices in a quiet room, not with ASHA workers' own recordings. A real Supabase project and a Render deployment have not been tested (see "What has been verified").
- A misheard word that still reads as a value (*"बुथार"* for *"बुखार"*) is kept as said. Only the read-back gives the worker the chance to catch it.
- The words for sounding unsure are a fixed list per language (`hedges`, `number_hedges` in each lexicon). In the first report the model's own confidence also counts. An answer to a question that sounds unsure in some other way, such as *"सात साल होगी"*, is taken as given.
- A queued visit whose confirmation the server cannot verify is not saved. This happens if it was confirmed by a build without signing, or under a different `CONFIRMATION_SECRET`. It stays on the phone marked "sync failed" and has to be recorded again.
- Visits saved while on the SQLite fallback stay on that server; they are not copied to Supabase later.
- Hindi and Bengali wording still needs native-speaker review.
- Supervisor access has no authentication (prototype).

## Licence

MIT. See `LICENSE`. Fonts remain under OFL-1.1, and third-party components keep their own licences (`NOTICE`).
