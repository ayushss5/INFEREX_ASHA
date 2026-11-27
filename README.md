# Bolo ASHA — बोलो आशा · বলো আশা

**An ASHA worker records a household visit by speaking, in her own language.** Bolo ASHA turns what she says into a structured visit record. It asks one short spoken question at a time for anything missing or unclear, reads the record back for a yes or no, and saves it. It also shows an *illustrative* incentive estimate, and gives the ANM supervisor a desktop review with CSV export.

Hackathon prototype — Scaler × Wispr Flow, Round 2 (Healthcare access). One core flow, end to end.

> **Everything in this repository is synthetic demo data.** Incentive amounts use illustrative sample rates — **not official NHM/government rates**.

## Run it

```bash
docker compose up --build
```

Open **http://localhost:8080**. The ANM supervisor view is at **http://localhost:8080/supervisor**.

No API keys, no `.env` file and no model downloads are needed. The app starts in **scripted demo mode**. Requires Docker Compose v2.24 or later.

## What works, and how

| Capability | In the default demo | Optional live mode |
|---|---|---|
| Speech in | **Scripted**: tap a sample line (labelled "scripted"), or type | Microphone → Sarvam speech recognition *(interface ready, not enabled in this build)* |
| Understanding | **Rule-based extraction** (deterministic, per-language rules) | Local open-weight LLM via Ollama (`OLLAMA_URL`) |
| Speech out | Prerecorded clips where present; text is always on screen | Sarvam TTS *(interface ready, not enabled in this build)* |
| Clarifying questions, read-back, yes/no, corrections | Real, in all modes | same |
| Saving, offline queue, sync, incentives, supervisor CSV | Real, in all modes | same |

The banner always says which mode is active (`DEMO MODE — scripted speech and rule-based extraction.`). If a live provider fails, that step falls back to the demo provider and the screen says so.

### The flow

1. Choose a language. The choice persists, and English health words never switch it.
2. Press **Bolo**, then describe the visit. In demo mode, tap a scripted sample line or type it; in live mode, speak. Example: *"आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा। दो बच्चों का measles का टीका बाकी है, नहीं, सिर्फ एक का।"*
3. The register fills in. The self-correction "two… no, only one" gives **1**, names are kept verbatim, and code-mixed terms (PHC, measles) are understood.
4. Anything missing is asked for one question at a time (*"रमेश जी के बेटे की उम्र कितनी है?"*). After two unclear answers, a number pad or large choices appear, with a "don't know" option.
5. The app reads the record back. "Yes" saves it. "No" or "yes, but…" asks what to change and patches only that field.
6. Saved: the record stamp lands, the illustrative incentive ledger updates, and the record goes to the supervisor.

## Languages

| Language | Status |
|---|---|
| Hindi | Demo flow working end to end; copy awaiting native-speaker review |
| Bengali | Demo flow working end to end; copy awaiting native-speaker review |
| English | Demo flow working end to end |
| The other 20 scheduled languages | **Planned**: listed in the registry, not supported |

Each language is a folder in `languages/<code>/`: UI strings, spoken prompts, yes/no and number vocabulary, rules, and test cases. The engine has no language-specific code. Adding a language means adding a pack and passing its tests. A pack is marked `verified` only after native-speaker review.

## How it is built

```
Browser (Vite + React + TS PWA) ──► FastAPI (one container) ──► SQLite
  conversation state, IndexedDB outbox      normalise → extract → validate → plan next question
  WAV recorder (16 kHz), level-driven ring  providers: STT | extraction | TTS (demo + optional live)
```

- **The server never trusts a model blindly.** Every extracted field must quote evidence from the transcript. Names that were never said are removed. Low confidence, out-of-range values or contradictions mark a field "check this". Required fields never default.
- **The next question is chosen by rules, not by the model**, and corrections are field-level patches with a visible history.
- **Offline** means the app shell opens offline and confirmed visits queue in IndexedDB, then sync idempotently by UUID. Speech and understanding need the server; **no offline AI is claimed**.

## Configuration (all optional)

| Variable | Default | Purpose |
|---|---|---|
| `EXTRACTION_PROVIDER` | `auto` | `auto` uses Ollama if reachable, else rules · `rules` · `ollama` |
| `OLLAMA_URL` | unset | e.g. `http://host.docker.internal:11434`. Run Ollama **natively on the host**: Docker on macOS has no GPU access |
| `OLLAMA_MODEL` | `qwen3:8b` | Provisional default; `benchmark/` compares Qwen3-8B and Gemma 4 E4B, and has not been run on a model yet |
| `SARVAM_API_KEY` | unset | Reserved for optional Sarvam speech. When used, audio is sent to Sarvam AI's servers |
| `DATABASE_URL` | `sqlite:////data/bolo.db` | SQLite file (Docker volume `bolo-data`) |
| `DEMO_SEED` | `true` | Seed clearly labelled synthetic workers and visits on first start |

Copy `.env.example` to `.env` to set any of them.

## Dependencies, costs, failure modes

| Dependency | Licence / cost | If it fails |
|---|---|---|
| FastAPI, SQLAlchemy, Pydantic, httpx, uvicorn | MIT / BSD, free | — |
| React, Vite, idb, Workbox | MIT, free | — |
| Anek Devanagari / Bangla / Latin fonts | OFL-1.1, free, self-hosted | System fonts |
| Ollama + Qwen3-8B or Gemma 4 E4B *(optional)* | Apache-2.0 weights; runs on the host, no per-request fee; ~6–7 GB RAM for an 8B model at 4-bit | 15 s timeout or error → rule-based extraction, with a visible notice |
| Sarvam STT/TTS *(optional, not enabled here)* | Paid API with small free credit; external processing | Falls back to scripted speech; text always shown |
| Render free plan *(hosted demo)* | Free; sleeps after 15 min idle, data resets on restart | Cold start ≈ 1 min; data re-seeds |

All licences are MIT-compatible. certifi (a transitive dependency) is MPL-2.0 and used unmodified. See `NOTICE`.

## Privacy and safety

- Demo data only. Every seeded record is `is_synthetic` and labelled "Demo data".
- Logs carry record IDs, never transcripts or names. Speech URLs carry a hash, not text.
- Uploaded audio is processed in memory and not stored.
- No diagnosis fields. Symptoms and referrals are stored as the worker said them.
- No regulatory compliance is claimed. This is a prototype.

## Hosted demo

`render.yaml` deploys the scripted demo only (rules, no Ollama, no keys). It does not depend on any laptop or GPU.

## Development

```bash
# backend (Python 3.12)
cd backend && uv venv .venv --python 3.12 && uv pip install -r requirements-dev.txt --python .venv/bin/python
.venv/bin/pytest                                   # 141 tests
# frontend (Node 22+)
cd frontend && npm ci && npm test                  # unit tests
npx playwright install chromium && npx playwright test   # end-to-end: hi/bn/en flows, supervisor, offline, a11y
# extraction benchmark
backend/.venv/bin/python benchmark/run.py --provider rules
```

## Limitations

- The demo's speech is scripted, and the rule-based extractor handles the scripted scenarios and close paraphrases only.
- Live speech recognition and TTS are designed behind interfaces but not enabled in this build.
- Hindi and Bengali wording still needs native-speaker review.
- Supervisor access has no authentication (prototype).

## Licence

MIT. See `LICENSE`. Fonts remain under OFL-1.1 (`NOTICE`).
