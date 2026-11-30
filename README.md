# Bolo ASHA — बोलो आशा · বলো আশা

**An ASHA worker records a household visit by speaking, in her own language.** Bolo ASHA turns what she says into a structured visit record. It asks one short question at a time for anything missing or unclear, reads the record back for a yes or no, and saves it. It also shows an *illustrative* incentive estimate, and gives the ANM supervisor a desktop review with CSV export.

Hackathon prototype — Scaler × Wispr Flow, Round 2 (Healthcare access). One core flow, end to end.

> **Everything in this repository is synthetic demo data.** Incentive amounts use illustrative sample rates — **not official NHM/government rates**.

## Quick Start — Hackathon Evaluation

Use Docker Desktop, or Docker Engine with Docker Compose 2.24 or later. The first build needs internet access for the base images and dependencies. Have port 8080 available.

```bash
git clone https://github.com/ayushss5/INFEREX_ASHA.git
cd INFEREX_ASHA
docker compose up --build
```

Open **http://localhost:8080/** once the terminal shows that Uvicorn is running. Bolo ASHA opens on the Hindi, Bengali, and English language picker. The container creates its SQLite database and signing key in a named volume on first start.

- **Try a scripted visit.** Select **Try the demo** or open **http://127.0.0.1:8080/?demo=1**. Pick a language and start a visit. Use the labelled sample lines to report a visit, answer the missing age question, correct a value at read-back, and explicitly confirm the revised record. Open **My Visits** to review it.
- **Try browser speech with fictional data.** Open **http://localhost:8080/** in a standalone browser, select Bengali, Hindi or English, and register a fictional worker. Select **New visit**, read the audio disclosure and choose **I agree** if browser recognition is offered. Allow microphone access and review the transcript before sending it. Browser recognition may use an online service. If the browser cannot transcribe, use your device's dictation in the text box where available, or type. Use fictional information with browser recognition and device dictation.
- **Try typing.** Open the root URL, pick a language, and enter a fictional worker name and village. You can type a visit, answer questions, correct the read-back, and save. For hosted extraction, select the fictional-data consent checkbox before sending the report. Rules work best with the sample scenarios and close paraphrases.
- **Review and export.** Open **http://127.0.0.1:8080/supervisor?demo=1** to include the scripted visits. Use **Export CSV**. The local evaluation dashboard is open for fictional data.

The default command needs no `.env`, API keys, model downloads, Python, or Node.js on the host. Docker needs internet access for an uncached build. Hosted extraction needs internet access at runtime. If the page cannot connect, run `docker compose ps` and `docker compose logs app`. **http://127.0.0.1:8080/api/health** checks the API and database. If Docker reports that port 8080 is in use, free that port and rerun the startup command. To stop the evaluation and keep its records, run `docker compose down`.

### Cloud Gemma 4 for judges

Compose uses the deployed Render gateway for opted-in fictional visits with hosted `gemma-4-26b-a4b-it`. The visit screen asks permission before sending reviewed transcript text to Render and Google. The judge container keeps the visit database locally. The app uses local rules before opt-in, in scripted demos, and during gateway cold starts, outages, or throttling. Use fictional information throughout the public demo.

English, Bengali, and Hindi each completed a fictional visit with genuine hosted extraction through Render. The audit also observed intermittent upstream HTTP 503 and a Hindi response that failed schema validation. Local rules handled these failures, and the running app resumed hosted extraction after cooldown. The [cloud deployment guide](docs/CLOUD_GEMMA_DEPLOYMENT.md) and [submission verification report](docs/HACKATHON_SUBMISSION_VERIFICATION.md#l-deployed-gateway-and-clean-judge-startup) describe the tests. See [native setup](#enabling-the-live-components-optional) for local voice services.

### Browser voice and household clarification

Voice availability depends on the browser, microphone permissions and language. Use HTTPS or localhost for recording. The Docker app can recognise fictional speech through the browser when the browser exposes a working service. Device dictation can fill the text box on systems that offer it. **Listen on this device** appears when the browser reports an installed local voice for the selected language. Configured native recognition and synthesis take priority. See the [cross-browser acceptance results](docs/HACKATHON_SUBMISSION_VERIFICATION.md#m-cross-browser-and-household-acceptance).

A household count alone leaves illness status open. After a **Yes**, the app asks for the person, symptoms, duration, referral and the facility when a referral was made. A stated **No** differs from **I don't know**, which is recorded as unknown and flagged for review. Hosted and rules-based extraction use the same confirmation requirements.

## Run locally in live mode

Use the project's backend Python environment (`backend/.venv`) and install the frontend dependencies with `npm ci --prefix frontend` if needed. Start Ollama locally and check `ollama list` for `gemma4:latest`. Start each command below in its own terminal, from the repository root.

```bash
scripts/run-asr.sh
scripts/run-tts.sh
bash scripts/run-app.sh
```

Open **http://127.0.0.1:8080/** in a standalone browser. Choose Hindi, Bengali, or English, enter your name and village, and start a visit. Allow microphone access when asked. Tap once to record and again to transcribe. Review the transcript before sending it. The supervisor view is at **http://127.0.0.1:8080/supervisor**.

Check **http://127.0.0.1:8080/api/capabilities** for the speech services, Gemma and storage. The ASR and TTS sidecars report model load status at **http://127.0.0.1:8765/health** and **http://127.0.0.1:8766/health**. The native launcher builds the latest frontend and uses `backend/bolo-local.db` by default.

For an explicit sample session choose **Try the demo** on the language screen, or open **http://127.0.0.1:8080/?demo=1**. Docker Compose remains available with `docker compose up --build`.

## What works, and how

| Capability | Explicit demo | Live |
|---|---|---|
| Speech in | **Scripted**: tap a sample line (labelled "scripted"), or type | Configured ASR uses **AI4Bharat IndicConformer** for Hindi and Bengali and **faster-whisper large-v3-turbo** for English. When ASR is unavailable, compatible browsers can recognise fictional speech with explicit consent. Every recognised transcript is reviewed before use. |
| Speech out | Text and optional on-device browser playback | `tts/` sidecar: **AI4Bharat Indic-TTS** (FastPitch + HiFi-GAN) speaks every question and the read-back in Hindi, Bengali and English, with stop and listen-again |
| Understanding | **Rule-based extraction** (deterministic, per-language rules) | **Gemma 4** running locally through Ollama, used automatically when present |
| Storage | Local SQLite in a Docker volume | **Supabase / PostgreSQL** via `DATABASE_URL` |
| Clarifying questions, read-back, yes/no, corrections, confirmation | Real, in all modes | same |
| Offline queue and sync, incentives, supervisor review, CSV | Real, in all modes | same |

The banner shows the selected mode. Live mode uses the worker’s recording or typed words. If Gemma is unavailable, the app labels the rule-based extraction fallback. Demo clips require an explicit demo session. If the database is unreachable at startup, the app keeps running on local SQLite and both screens say so; it never claims Supabase while on the fallback.

With live speech, a silent or unusable recording is refused rather than transcribed, and she is asked to record again. If the speech service itself fails, the screen says so in her language and offers typing; the app checks again every 15 seconds and brings the microphone back when the service returns. Each transcript line is labelled spoken, typed or scripted, and the label is kept with the visit.

### Programme-aware visits

Besides illness reports, vaccination and general home visits, the app recognises three programme visits and asks only
for the facts the official guidelines say an ASHA records, one question at a time:

| Visit | Asked for | Official basis |
|---|---|---|
| Pregnancy (antenatal care) | the woman's name, months pregnant, antenatal check-ups so far; referral if she reports a danger sign | ASHA Module 6; MoHFW antenatal care guidelines (2010); MCP card |
| Newborn (HBNC; SSBSK 2026) | the mother's name, baby's age in days (0–42), born at home or in a facility, breastfeeding | HBNC Operational Guidelines (2014); SSBSK Operational Guidelines (2026) |
| Young child (HBYC; SSBSK 2026) | the child's name, age in months, age-appropriate vaccines done as per the MCP card | NHSRC HBNC/HBYC handbook; SSBSK (2026) |

The rules, with each source's URL, page and quote, are in [`backend/app/knowledge/programs.json`](backend/app/knowledge/programs.json).
They are kept out of the Gemma prompt: Gemma only extracts what was said; the backend decides what is required and asks.
Nothing is diagnosed, no eligibility is decided, and tasks outside the ASHA's role (examinations, vaccinations,
medicines) are not asked about. A general household visit is never pushed into a programme.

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

**Gemma 4 extraction.** Install [Ollama](https://ollama.com) **natively on the host** (Docker on macOS has no GPU access) and run `ollama pull gemma4`. For Docker Compose, set `GEMMA_ENABLED=true` in `.env` and run `docker compose up`. The default Ollama address is `http://host.docker.internal:11434` in Compose and `http://localhost:11434` for a native run. Set `OLLAMA_BASE_URL` if your Ollama uses a different reachable address. The backend loads the model when it first uses it and keeps it loaded for `GEMMA_KEEP_ALIVE` (30 min).

Check it with `curl localhost:8080/api/health/extraction`: it reports whether Ollama is reachable, whether `GEMMA_MODEL` is installed and loaded, and why not. The worker's screen shows "Extraction: live · ollama:gemma4:latest", or the demo banner.

Measured on a 16 GB MacBook Air: Gemma 4 (8B, Q4_K_M) uses about 3.9 GB, fully on the GPU; the app container about 65 MB. A visit's first extraction takes about 6–12 s (median 8 s), each later answer or correction about 2 s, and a cold model load about 3 s. Ollama serves one request at a time: three simultaneous visits finished in 9, 17 and 26 s, all within the 30 s limit; a fourth would fall back to rules, with the notice. Loading a second model at the same time (e.g. while benchmarking) is what pushed this machine into memory pressure. Lower `GEMMA_KEEP_ALIVE` if memory is tight.

**AI4Bharat speech recognition.** See [`asr/README.md`](asr/README.md). You accept the model's terms on Hugging Face, put `HF_TOKEN` in `.env`, run the sidecar natively (about 2.4 GB download), and set `ASR_URL=http://host.docker.internal:8765`. The microphone then appears for Hindi and Bengali. For English, install and cache the separate local Whisper checkpoint using the English setup in the sidecar guide.

**AI4Bharat speech output.** Follow [`tts/README.md`](tts/README.md) to start the TTS sidecar and set `TTS_URL=http://host.docker.internal:8766` for Compose. Questions and read-back remain available as text without TTS.

**Supabase.** See [`supabase/README.md`](supabase/README.md). Apply `supabase/migrations/20261127000000_init.sql`, then set `DATABASE_URL` to the project's Postgres connection string. Row-level security is enabled with no public policies, so the Supabase API keys cannot read the tables; only the server's own connection can.

### Where visits and the signing key are kept

A save needs the server's signature on the confirmation, so the signing key must outlive the app process just like the visits do. Neither the key nor `CONFIRMATION_SECRET` is ever committed (`bolo-confirmation.key` is git- and Docker-ignored).

- **Docker Compose:** the `bolo-data` volume holds `bolo.db` and `bolo-confirmation.key` (created on first start, owner-only). Both survive restarts, `docker compose down` and rebuilds, and every container using the volume shares the key. `docker compose down -v` deletes both.
- **Render (`render.yaml`):** a 1 GB disk at `/data` keeps the database, and Render generates `CONFIRMATION_SECRET` once and keeps it. Disks need a paid instance type, so the blueprint uses `0.5c-512mb`. In production mode (`APP_ENV=production`) the app refuses to start without the disk rather than keep visits in a file that disappears on the next deploy.
- **Supabase / PostgreSQL:** set `CONFIRMATION_SECRET` to the same value for every app process and host. Without it the key file goes to `DATA_DIR` (the volume in Docker); with no such folder the key lasts only for that process, and the log says so.

## Deploying to Render

The repository's `render.yaml` describes one Docker **web service** that serves both the API and the built web app.
Deploy it as a Blueprint (New → Blueprint → this repository, branch `main`), or create a Web Service by hand with:

| Setting | Value |
|---|---|
| Runtime | Docker |
| Branch | `main` |
| Root Directory | *empty* (the repository root). Not `backend/`: Docker services cannot see files outside their root directory, and `./Dockerfile` copies `frontend/`, `languages/` and `demo/` |
| Dockerfile Path | `./Dockerfile` |
| Docker Build Context | `.` |
| Docker Command | *empty*: the image runs `uvicorn` on `0.0.0.0:$PORT` (Render sets `PORT`, default 10000) |
| Health Check Path | `/api/health` (200 only when the database answers a query) |
| Instance and disk | `0.5c-512mb` with a 1 GB disk mounted at `/data` (disks need a paid instance) |

**Environment variables** (names only; enter values in the dashboard, never in the repository):

| Variable | Needed | What for |
|---|---|---|
| `APP_ENV` | yes: `production` | Refuses to start, saying why in the log, if visits would be lost (no disk under the SQLite file, or an unreachable PostgreSQL), if the signing key would not survive a restart, or without `SUPERVISOR_PASSWORD` |
| `SUPERVISOR_PASSWORD` | yes | HTTP Basic password (any user name) for `/supervisor`, the all-visits list, the worker list and the CSV export |
| `CONFIRMATION_SECRET` | yes (the blueprint generates it) | Signs read-backs and confirmations; must stay the same across deploys |
| `DATABASE_URL` | yes | `sqlite:////data/bolo.db` on the disk, or a Supabase/PostgreSQL URL (then the disk is not needed) |
| `DEMO_SEED` | `false` in production | Sample records; the explicit demo (`/?demo=1`) works without them |
| `GEMMA_ENABLED`, `OLLAMA_BASE_URL`, `OLLAMA_API_KEY`, `GEMMA_MODEL` | for Gemma | A remotely hosted Ollama (see below) |
| `ASR_URL`, `ASR_API_KEY` / `TTS_URL`, `TTS_API_KEY` | for speech in / out | The speech services (see below) |

**AI services are not in the web image.** Without them the deployed app still records visits: extraction is rule-based,
the worker types instead of speaking, and questions are shown as text. The service panel says which are missing.

- **Gemma 4 (Ollama)** needs a GPU host; Render has none, and an 8B model on Render's CPUs would exceed the 30 s turn
  limit. Run Ollama with `gemma4` on a GPU machine or provider, put it behind HTTPS with a bearer-token check, and set
  `GEMMA_ENABLED=true`, `OLLAMA_BASE_URL`, `OLLAMA_API_KEY`. A wrong key shows as "refused the request (HTTP 401)" in
  the service panel, not as a missing model.
- **Speech recognition** (`asr/`): `docker build -f asr/Dockerfile -t bolo-asr .` (CPU; about 5 GB of memory; set
  `HF_TOKEN`, a disk or volume at `/models`, and `ASR_API_KEY`). On Render it can run as a **private service**
  (no public URL) on an instance with at least 8 GB; set the web service's `ASR_URL` to its private address
  (`http://<service-name>:8765`) and `ASR_API_KEY` to the same key.
- **Speech output** (`tts/`): `docker build -f tts/Dockerfile -t bolo-tts .` (CPU; about 3 GB for three languages;
  a disk or volume at `/models`; `TTS_API_KEY`), deployed the same way, with `TTS_URL` and `TTS_API_KEY` on the web service.

These cost money (instances with several GB of memory, a GPU host) and are not in `render.yaml`, so applying the
Blueprint never creates paid AI services without your decision.

**Troubleshooting**

- *Deploy fails, log says "not on a persistent disk"*: add the disk at `/data`, or set `DATABASE_URL` to PostgreSQL.
- *"SUPERVISOR_PASSWORD must be set in production"*: set it in the dashboard.
- *"database … is not reachable at startup"*: check `DATABASE_URL`, Supabase's pooler host and that the project is not paused. The app deliberately does not fall back to a temporary file in production.
- *Health check fails after a while*: `/api/health` returns 503 while the database does not answer.
- *The microphone does not appear*: speech recognition is not configured (`ASR_URL`), or the browser blocked the microphone (the app names which; use Chrome, Edge or Safari over HTTPS).
- *Supervisor page asks for a password*: user name anything, password `SUPERVISOR_PASSWORD`.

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
| Live services in a real browser (28 Nov 2026) | A disposable app instance with real IndicConformer, Whisper, Gemma 4 and Indic-TTS, driven in Chromium with synthetic speech fed to the app's own recorder: Hindi, Bengali and English illness visits and a spoken Hindi pregnancy visit reached a saved record; every question and read-back was synthesised and played to the end; records appeared in My Visits and the supervisor view and survived a server restart |
| Programme visits with real Gemma | Pregnancy ("approximately five months" is asked again), newborn (mother's name, birth place, breastfeeding asked) and young child (vaccines never assumed), in English, plus Hindi pregnancy and Bengali newborn: 5 real-model tests (`backend/tests/live`, 27 in all) |
| English speech | 21 synthetic Indian-English cases: 2.1–3.3 % WER for macOS voices, 8.2 % for the Indic-TTS voice; numbers 12/12 ([benchmark](asr/README.md#english-benchmark)) |
| Production container (28 Nov 2026) | The `Dockerfile` image in production mode: refuses to start without a disk, without a supervisor password, or with PostgreSQL unreachable; with a disk, visits survive a restart and a redeploy, a visit confirmed before a restart saves after it, duplicates are stored once; with PostgreSQL 16 the same, and health turns 503 during an outage and back; the supervisor routes need the password; Gemma through a token-checking proxy, IndicConformer, Whisper and Indic-TTS work from inside the container |
| **Not yet verified** | ASHA workers' own voices and field noise (synthetic voices only); a Render deployment (nothing has been deployed; the image was built for arm64 here, Render builds for amd64); the `asr/` and `tts/` images with real models; a GPU-hosted Ollama; a real Supabase project; native-speaker review of Hindi and Bengali wording |

## Languages

| Language | Status |
|---|---|
| Hindi | Demo flow working end to end; live Gemma 4 and live speech verified (synthetic voices); copy awaiting native-speaker review |
| Bengali | Demo flow working end to end; live Gemma 4 and live speech verified (synthetic voices); copy awaiting native-speaker review |
| English | Live speech via local Whisper Turbo, verified with synthetic Indian-English browser input. See the [speech benchmark](asr/README.md#english-benchmark). |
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
| `GEMMA_ENABLED` | `false` in Docker Compose, `true` natively | `true` attempts live extraction when Ollama is reachable. `false` uses rules only |
| `OLLAMA_BASE_URL` | `http://localhost:11434` natively; `http://host.docker.internal:11434` in `docker compose` | Where the backend finds Ollama (old name `OLLAMA_URL` also works) |
| `GEMMA_MODEL` | `gemma4:latest` | Must match `ollama list`; chosen by [benchmark](benchmark/RESULTS.md) (old name `OLLAMA_MODEL` also works) |
| `GEMMA_TIMEOUT_S` | `30` | After this a Gemma step falls back to rules, with a notice (the browser waits 45 s) |
| `GEMMA_KEEP_ALIVE` | `30m` | How long Ollama keeps the model in memory after the last request |
| `EXTRACTION_PROVIDER` | `auto` natively, `judge` in Compose | `auto` and `ollama` use native Ollama when enabled. `judge` can use an explicitly enabled Ollama or a configured HTTPS gateway. `cloud` selects the HTTPS gateway. `rules` uses deterministic extraction. |
| `CLOUD_GEMMA_GATEWAY_URL` | deployed Render origin in Compose, unset natively | HTTPS origin for `judge` or `cloud`. An explicit empty value disables the default Compose gateway. Set `GOOGLE_API_KEY` only in the gateway environment. |
| `ASR_URL` | unset | AI4Bharat sidecar, e.g. `http://host.docker.internal:8765` |
| `ASR_TIMEOUT_S` | `45` | Speech recognition timeout (below the browser's 60 s limit) |
| `HF_TOKEN` | unset | Read only by the `asr/` sidecar, to download the gated model |
| `DATABASE_URL` | `sqlite:////data/bolo.db` | SQLite file (Docker volume `bolo-data`), or a Supabase/Postgres connection string |
| `CONFIRMATION_SECRET` | unset | Signs every read-back and confirmation; a save needs the signature. Unset: a key file `bolo-confirmation.key` beside the SQLite database, or in `DATA_DIR`. Set one long random value (the same everywhere) for PostgreSQL on several hosts, or wherever there is no persistent volume |
| `DATA_DIR` | `/data` | Persistent folder for that key file when the database is not a local SQLite file |
| `DEMO_SEED` | `true` | Seed clearly labelled synthetic visits on first start (the three demo workers always exist) |
| `APP_ENV` | `development` | `production`: refuse to start on non-persistent storage, an unreachable database, a temporary signing key, or without `SUPERVISOR_PASSWORD` |
| `SUPERVISOR_PASSWORD` | unset | HTTP Basic password for the supervisor page, all-visits list, worker list and CSV export (unset: open, development only) |
| `OLLAMA_API_KEY`, `ASR_API_KEY`, `TTS_API_KEY` | unset | Bearer tokens for model services hosted elsewhere; the `asr/` and `tts/` services require theirs when `ASR_API_KEY` / `TTS_API_KEY` is set |
| `TTS_URL` | unset | Indic-TTS speech-output service, e.g. `http://127.0.0.1:8766` |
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
- Hindi and Bengali wording still needs native-speaker review, including every programme question and read-back.
- Programme visits cover only what the cited documents support. Danger signs are recorded and lead to a referral question only when she reports them; the app does not run a danger-sign checklist. The baby's weight is not asked (decimals need a reviewed spoken format). Whether a state follows the HBNC 2014 or SSBSK 2026 visit schedule was not verified, so the app records the baby's age and does not judge whether a visit was on schedule.
- English recognition takes about 5–6 s per sentence on this Mac's CPU, and the Indic-TTS English voice is less clear than the Hindi and Bengali ones ("fever" can sound like "favor").
- Supervisor access is one shared password (`SUPERVISOR_PASSWORD`); there are no individual supervisor accounts, and the worker app has no login (a worker's own records are reached by her unguessable id).

## Licence

MIT. See `LICENSE`. Fonts remain under OFL-1.1, and third-party components keep their own licences (`NOTICE`).
