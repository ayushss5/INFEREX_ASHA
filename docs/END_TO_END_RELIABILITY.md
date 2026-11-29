# Bolo ASHA end-to-end reliability

## What the checks exercise

- The live API benchmark runs one Hindi, one Bengali, and one English visit. Each asks for a missing age, rejects a hedged reply, accepts a clear age, synthesizes the question and read-back, applies a household-count correction, rejects a stale signed confirmation, rejects a draft save, and saves the explicitly confirmed data once. It reopens a new app instance against the same disposable SQLite file and queries the persisted visit.
- The Chromium benchmark uses the normal worker setup, browser microphone capture, real providers, transcript review, spoken read-back, and SQLite reads. The microphone uses generated audio and browser-granted test permission. The separate Playwright regression suite covers offline outbox recovery, demo flows, supervisor export, keyboard use and WCAG contrast. Backend tests cover provider/timeout failures, missing and negated evidence, multi-patient corrections, signed confirmation tampering, and idempotency.
- Live synthesized questions use one opaque replay URL for each prepared personalized question. The opening instruction may be reused. No patient audio is placed in the browser's persistent audio cache. The signed visit and queue formats are unchanged.

## Results

All three live API visits passed before and after the changes. The median literal age turn moved from 3.40 s to 18.10 ms. The median elapsed workflow from test worker creation through verified save and history moved from 20.58 s to 16.67 s. Each set has three visits, one per language. The save medians were 17.70 and 19.06 ms. Corrected read-back audio reached the client in 560 and 910 ms respectively. [Baseline](../benchmark/results/quality/workflow-baseline.json) · [Final](../benchmark/results/quality/workflow-final.json)

Chromium completed three of three live visits and recovered the identical records after a server restart. Stop-to-transcript times were 0.84 s for Hindi, 1.17 s for Bengali, and 7.11 s for English, one sample each. The simulated reviewer supplied the reference wording in each language. Bengali had several recognition errors and English turned the fictional name “Rekha” into “Brickhair.” The browser verification checks recovery through review and correction when the recognizer is imperfect. The first browser harness checked the supervisor table before the fetch completed. All three rows had been saved in SQLite, and the harness passed after waiting for the rendered row. [Browser results](../benchmark/results/quality/browser-final.json)

The final non-live backend suite passed 547 tests with 54 opt-in cases skipped. The opt-in suites passed separately: 27 real Gemma regressions and 27 isolated PostgreSQL tests, with the migration and row-security checks passing. Frontend passed 104 unit tests and all 16 Playwright regressions. ASR passed 81 unit tests. The live app rejected one second of digital silence in all three languages, with HTTP 422 and no transcript. [Silence check](../benchmark/results/quality/stt-silence.json)

## Commands

```bash
backend/.venv/bin/python -m pytest backend/tests -o addopts='' -q
BOLO_LIVE_OLLAMA=1 backend/.venv/bin/python -m pytest backend/tests/live -o addopts='' -q
bash scripts/test-postgres.sh -o addopts=''
asr/.venv/bin/python -m pytest asr/tests -o addopts='' -q
npm --prefix frontend test
npm --prefix frontend run build
PYTHONPATH=backend backend/.venv/bin/python -m benchmark.quality_workflow --out /tmp/workflow.json
BOLO_QUALITY_OUT=/tmp/browser.json node benchmark/quality_browser.mjs
```

For the browser regression suite, use a disposable path for SQLite and screenshots.

```bash
bolo_test_tmp=$(mktemp -d /tmp/bolo-quality-e2e.XXXXXX)
TMPDIR="$bolo_test_tmp" BOLO_SCREEN_DIR="$bolo_test_tmp/screens" \
  npm --prefix frontend run e2e -- --output "$bolo_test_tmp/results"
```

## Deployment and remaining verification

The checks run on a local Apple Silicon machine with one configured local model per function. The app's latest build is served by the existing native launcher. There is no change to migrations, database configuration, authentication, public infrastructure or paid services. The new speech timing header and optional review field work with existing clients.

The physical Safari microphone, audible sound on physical speakers, different accents and speaking rates, mobile-network latency, short spoken affirmations in background noise, and consented ASHA field recordings remain outside the verified dataset. No performance or accuracy claim extends to those scenarios.
