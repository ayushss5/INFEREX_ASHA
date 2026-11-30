# Bolo ASHA hackathon submission verification

29 November 2026, IST · Scaler × Wispr Flow Round 2

The latest independent release results are in [section I](#i-final-round-2-release-audit). Sections A–H cover the earlier engineering and credential audit snapshots.
The browser-speech follow-up is in [section J](#j-browser-speech-for-judges).
The pre-deployment Gemma audit is in [section K](#k-cloud-gemma-4-candidate). The current Docker submission verdict and deployed results are in [section L](#l-deployed-gateway-and-clean-judge-startup).

The local submission candidate passed the clean Docker startup and multilingual workflow checks. At the time of verification, GitHub was public and served revision `78a057aca5529439a016b5f789208b99e1ca6dba`. The results below apply to the recorded snapshot. Later changes require verification against the published revision.

## A. Official requirements compliance matrix

The requirements below are from the supplied Round 2 brief. The status applies to the local candidate unless the row explicitly refers to GitHub. Commands use the local audit variables defined below. Evidence filenames are relative to the temporary audit directory.

| Official requirement | Verification method and exact command | Observed result | Status and evidence |
|---|---|---|---|
| Working prototype | `bash "$AUDIT_ROOT/final-tests.sh"` ran the existing browser suite and independent browser and API checks. | Worker setup, clarification, correction, signed confirmation, saving, reopening, supervisor review and export worked in Hindi, Bengali and English. | **PASS** · `evidence/final-verification.log` |
| Public GitHub repository | Anonymous `git -c credential.helper= clone --no-checkout https://github.com/ayushss5/INFEREX_ASHA.git "$AUDIT_ROOT/public-clone"` with system and global configuration, prompts and askpass disabled. | Unauthenticated GitHub API returned 200 and the clone fetched `78a057aca5529439a016b5f789208b99e1ca6dba`. | **PASS** · [GitHub repository](https://github.com/ayushss5/INFEREX_ASHA) |
| Compose file and one-command startup | `"$DOCKER" compose -p "$PROJECT" up --build` from the clean candidate. | Image built and Uvicorn completed startup. A preceding no-cache build independently installed frontend and backend dependencies. | **PASS** · `evidence/final-build.log`, `evidence/final-startup.log` |
| Published application port | `"$DOCKER" compose -p "$PROJECT" port app 8080` and `curl -fsS http://127.0.0.1:8080/api/health`. | Compose reported `0.0.0.0:8080`. Health reported `{"ok":true,"database":"ok"}`. | **PASS** · `evidence/final-verification.log`, `evidence/final-health.json` |
| Actual application at the exposed port | `node "$AUDIT_ROOT/browser-runner/judge.mjs" http://127.0.0.1:8080 "$AUDIT_ROOT/evidence/final-judge-screens"` in Chromium. | Bolo ASHA's language picker rendered at `/`. Bundled JavaScript and CSS loaded. The browser recorded zero console errors and zero uncaught page errors. | **PASS** · `evidence/final-judge.log`, `evidence/final-judge-screens/root.png` |
| Main screen starts without secret API keys | `"$DOCKER" compose -p "$PROJECT" exec -T app python - < "$AUDIT_ROOT/check_runtime.py"` and the Chromium check above. | No populated app credentials, Hugging Face token, external database URL, supplied confirmation secret, or model paths. The root screen loaded. | **PASS** · `evidence/final-verification.log` |
| Unavailable optional features may show a configuration warning | `python3 -B "$AUDIT_ROOT/check_api.py" http://127.0.0.1:8080 initial "$AUDIT_ROOT/evidence/final-visits.json"` and the Chromium check above. | Gemma, speech recognition and speech output reported unavailable. Typing worked, a rules notice appeared, and scripted clips stayed in explicit demo mode. ASR returned a typed-input instruction. | **PASS** · `evidence/final-judge-screens/no-ai-status.png`, `evidence/nohost-verification.log` |
| Example environment file | `git ls-files --error-unmatch .env.example` and `python3 -B "$AUDIT_ROOT/security.py" "$AUDIT_ROOT/final"`. | The tracked example contains SQLite and other safe defaults, commented provider settings and empty credential placeholders. | **PASS** · [Environment example](../.env.example), `evidence/final-security.txt` |
| Starts without an environment file | `test ! -e .env`, `"$DOCKER" compose -p "$PROJECT" config`, and `"$DOCKER" compose -p "$PROJECT" up --build` from the candidate. | Configuration resolved with optional `.env` absent and the app became healthy. | **PASS** · `evidence/final-compose.yml`, `evidence/final-verification.log` |
| Approximately 300 or more original lines developed during the hackathon | `python3 -B "$AUDIT_ROOT/count_source.py" "$AUDIT_ROOT/final"` and `git log --reverse --format='%h %aI %s' HEAD -- backend/app frontend/src`. | The committed prototype contains 7,506 nonblank source lines excluding lines beginning with a comment marker, compared with 67 in the 27 November scaffold. The local candidate contains 8,238. | **PASS** · `evidence/source-counts.txt` |
| Optional live deployment link | Inspected the supplied acceptance criteria and the repository deployment documentation. No deployment command was used. | The supplied brief permits the link to be omitted. | **PASS** · optional item, no deployed service claimed |

The source count covers Python in `backend/app` and TypeScript/TSX in `frontend/src`. It excludes dependencies, lockfiles, generated output, tests, screenshots and other binary assets. The 27–28 November main history records the implementation of the rules, validation, planner, visit API and client workflow after the scaffold. This establishes project development during the event rather than individual authorship of each line.

## B. Clean-environment verification

The candidate was copied to a new temporary directory from tracked files and non-ignored untracked project changes. The initial baseline and the tested candidate each contained 342 files. The tested manifest SHA-256 is `3f3299d77123cfb8479db541579254f12a02abd32361df3c04fd0a321b9b5bf0`. This report was added after the test and is excluded by the Docker build context.

The verification used Docker Engine 29.9.3 and Docker Compose 5.7.1 on Apple Silicon. The temporary Docker CLI wrapper invoked `env -i` with a fresh Docker configuration and only the CLI path, home and daemon socket needed for execution. The new Compose project `boloaudit-final-qa9khb` had no volume at the start. The candidate contained no private `.env`, local database, model cache, virtual environment, `node_modules` or frontend build output. The separate Chromium runner installed its tooling from the npm lockfile and used fresh browser contexts.

```bash
# Verification commands. AUDIT_ROOT is the temporary audit directory.
DOCKER="$AUDIT_ROOT/docker"
PROJECT=boloaudit-final-qa9khb
cd "$AUDIT_ROOT/final"
test ! -e .env
"$DOCKER" compose -p "$PROJECT" config
"$DOCKER" compose -p "$PROJECT" --progress plain build --pull --no-cache
"$DOCKER" compose -p "$PROJECT" up --build
# Run in another terminal while Compose is up.
bash "$AUDIT_ROOT/final-tests.sh"
```

- **ARM64.** The no-cache build ran `npm ci`, `npm run build` and pip installation in Docker. The app reached healthy with restart count zero. `python -m pip check` found no broken requirements. The fresh volume contained the initialized SQLite database and a 64-byte signing key with mode `0600`. The browser loaded the real language picker and showed the resulting visits.
- **AMD64.** A separate no-cache build ran `"$DOCKER" build --platform linux/amd64 --pull --no-cache --progress plain -t boloaudit-qa9khb-amd64-final "$AUDIT_ROOT/debug2"`. The image started with a fresh volume via `"$DOCKER" run -d --platform linux/amd64 --name boloaudit-amd64-final-qa9khb -p 127.0.0.1:18082:8080 -e GEMMA_ENABLED=false --mount source=boloaudit-amd64-final-qa9khb-data,target=/data boloaudit-qa9khb-amd64-final`. It passed the three-language Chromium workflow and CSV download at port 18082. The build and execution used AMD64 emulation. Native x86-64 execution remains unverified. Evidence is in `evidence/amd64-final-build.log`, `evidence/amd64-health.json` and `evidence/amd64-judge.log`.
- **AI isolation.** The normal Compose run used the default disabled Gemma setting and no ASR or TTS URL. Typed inference records reported rules with `request_sent=false`. Docker Desktop can route to host Ollama when a client requests it, so a second run repeated the API workflow from inside the same ARM64 image with `--network none`, a separate fresh volume and unreachable loopback provider URLs. The API confirmed all three optional providers unavailable and completed all six workflows. Restart count stayed zero. Evidence is in `evidence/nohost-verification.log`.

```bash
N=boloaudit-nohost-final-qa9khb
"$DOCKER" run -d --name "$N" --network none \
  --mount "source=${N}-data,target=/data" \
  -e GEMMA_ENABLED=true -e OLLAMA_BASE_URL=http://127.0.0.1:11434 \
  -e ASR_URL=http://127.0.0.1:8765 -e TTS_URL=http://127.0.0.1:8766 \
  boloaudit-final-qa9khb-app
"$DOCKER" inspect -f '{{.HostConfig.NetworkMode}}' "$N"
"$DOCKER" exec -i "$N" python - http://127.0.0.1:8080 initial /tmp/fictional-visits.json \
  < "$AUDIT_ROOT/check_api.py"
```

The main browser screenshots are in `evidence/final-judge-screens/`, including `root.png`, `explicit-demo.png`, `no-ai-status.png`, the corrected and saved state for each language, and `supervisor.png`. Screenshots from the 16-test suite went to `evidence/final-playwright-screens/`.

## C. Functional verification

| Language | Explicit scripted demo | Model-free typed browser workflow | Supervisor and CSV |
|---|---|---|---|
| Hindi | Passed · labelled clip, missing age question, answer, correction, fresh read-back and confirmation. | Passed · registered, entered fictional lines, filled age 7, corrected houses 12 → 13, confirmed, saved and opened from My Visits. | Passed · opened the corrected record and found it in the export. |
| Bengali | Passed · labelled clip, missing age question, answer, correction, fresh read-back and confirmation. | Passed · registered, entered fictional lines, filled age 7, corrected houses 12 → 13, confirmed, saved and opened from My Visits. | Passed · opened the corrected record and found it in the export. |
| English | Passed · labelled clip, missing age question, answer, correction, fresh read-back and confirmation. | Passed · registered, entered fictional lines, filled age 7, corrected houses 12 → 13, confirmed, saved and opened from My Visits. | Passed · opened the corrected record and found it in the export. |

The API checked both modes in all three languages. A demo clip submitted from typed mode returned 422. Unconfirmed saves and altered records with an old confirmation signature returned 422. A yes with the stale read-back could not confirm the corrected record. All six successful saves returned `created=true` once and `created=false` on replay. Their exact payloads matched in worker and supervisor queries and exported rows.

The suite verified all six records after `"$DOCKER" compose -p "$PROJECT" restart app`. It saved a seventh visit whose confirmation was issued before the restart. After `"$DOCKER" compose -p "$PROJECT" up -d --force-recreate --no-build --wait --wait-timeout 60`, the container ID changed and the volume stayed the same. All seven records persisted and an eighth visit signed before recreation saved successfully. The same SQLite default served the entire workflow without Supabase or PostgreSQL credentials.

The production configuration check separately refused an absent supervisor password and an in-memory database even when a fixture supervisor password was present. Model quality, physical speech, hosted database parity and production deployment are outside the Docker submission evidence. Rule-based extraction is limited to supported report patterns and close paraphrases.

## D. Changes implemented

| File | Problem and root cause | Change and verification |
|---|---|---|
| [Dockerfile](../Dockerfile) | A clean build failed with TS2307 for two language JSON imports. The frontend stage copied the frontend subtree without its sibling language packs. | Replicated the frontend/languages directory relationship in the build stage and used the resulting asset path. ARM64 and AMD64 clean builds passed. |
| [docker-compose.yml](../docker-compose.yml) | The default probed the host's Ollama and therefore depended on host service availability to choose the extraction path. | Made host Ollama opt-in for Compose. Default config resolved without `.env` and typed inference reported rules with no provider request. |
| [.env.example](../.env.example) | The example described host model discovery as the default and omitted some optional settings. | Documented the Compose default and added commented optional service settings and blank token placeholders. Included in the snapshot and credential review. |
| [.gitignore](../.gitignore) | Only the exact `.env` name, basic database files and selected local folders were ignored. | Added environment variants, SQLite companion files, key formats, local agent configuration and recording patterns. `git check-ignore` confirmed the exclusions and the public example remained tracked. |
| [.dockerignore](../.dockerignore) | Local credential variants, agent files, test artifacts and TypeScript incremental output could enter the build context. | Added exclusion rules while allowing deliberately included WAV/MP3 samples under `demo/audio/`. A temporary sentinel build excluded private and generated paths and included the sample path. |
| [README.md](../README.md) | The top of the README led with the live stack. The default container workflow and model-free evaluation steps were difficult to find. | Added the requested Quick Start, exact clone/Compose commands, URLs and optional setup and troubleshooting. Used the same runtime invocation in the final clean test. |
| [AshaApp.tsx](../frontend/src/asha/AshaApp.tsx) | The navigation tabs were visible after a save, but the saved conversation still held the main screen. The additional Chromium check timed out waiting for My Visits. | Leaving the saved screen via navigation resets that finished session and opens the selected tab. The three-language browser checks opened the saved record from My Visits. |
| [hindi-demo.spec.ts](../frontend/tests/e2e/hindi-demo.spec.ts) | The existing browser test stopped at save and missed the navigation defect. | Extended the scripted Hindi regression to open the corrected record and return Home. The final suite passed 16/16. |
| This report | The handover and README contained earlier test claims without clean-candidate evidence for the current tree. | Recorded the exact checks, observed results, evidence and publication blockers. |

## E. Security audit

- **Historical Hugging Face fixture.** Follow-up inspection established that the match in `asr/tests/test_model.py:7` in commit `0a6ebf0e218d` was a dummy fixture with a predictable alphabet-and-digits suffix. The mocked tests used it to check argument forwarding and error redaction. It did not match the local `HF_TOKEN`. This finding requires no rotation.
- **Separate local Hugging Face exposure, 29 November 2026.** A Claude Code tool result at 17:24 IST recorded the exact value then configured as `HF_TOKEN` in the local `.env`. Hugging Face still accepted that credential when checked. An exact-value scan found no match in 379 tracked and non-ignored project files, 82 scoped terminal and benchmark outputs outside the Claude session, or 881 unique blobs reachable from local Git refs and reflogs. This establishes the exposure in the local session record. The audit cannot establish where other copies may exist.

### Local credential remediation status

| Check | Status | Evidence |
|---|---|---|
| Replacement differs and authenticates | **PASS** | Local exact comparison found different values. The Hub accepted the fine-grained replacement with HTTP 200. |
| Replacement can read the gated IndicConformer model | **PASS** | Authenticated file metadata requests returned HTTP 200 for `config.json` at the application's pinned revision and at `main`. The check used the Hub directly and transferred no weights. |
| Old token rejected by Hugging Face | **FAIL** | The Hub still returned HTTP 200 for the exposed token on the final check. |
| Account-side revocation | **PENDING** | The token owner must revoke the exposed token in Hugging Face. |
| Native ASR and live application | **PASS** | Only ASR restarted, using the existing launcher and the local replacement. ASR health passed and no download messages appeared in the restart log. Short fictional Hindi and Bengali samples transcribed through both the sidecar and the app API. The app and SQLite were healthy, and a fresh Chromium context loaded live backend data and worker setup. |
| Local credential storage and repository exclusion | **PASS** | `.env` has mode `0600`, is untracked and ignored, and is excluded by `.dockerignore`. `.env.example` contains no genuine Hugging Face token. |
| Project, staging, history and output scan | **PASS** | Neither genuine value matched in 379 project files or 882 unique blobs checked across the staging index, Git history and reflogs. The replacement had zero matches in 93 scoped logs and session outputs, including the ASR restart log. The old value remains in the original local Claude session record. |
| Credential-free Docker setup | **PASS** | Dockerfile, Compose and Docker ignore rules match the prior configuration. Compose resolved in an isolated directory without `.env` and passed no Hugging Face token to the app. |

**Security issue remains open until the exposed token is revoked.** The local application now uses the verified replacement.
- **Candidate and history.** The redacted scan covered 342 candidate files and 829 unique blobs from 103 reachable local commits. It found no other recognizable service token or private key material, private environment file, SQLite database or recording in that scope. Credential-bearing URIs reviewed were placeholders or isolated test fixtures. Git history includes an old VS Code settings file and an old machine-specific screenshot path. Both are absent from the candidate. The scan detects known patterns and candidate files and cannot establish the status of remote references unavailable in the local clone.
- **Exclusion test.** `git check-ignore .env .env.local backend/.env.staging backend/bolo-local.db backend/bolo-local.db-wal backend/scratch.sqlite3 backend/bolo-confirmation.key .claude/settings.json .aws/config capture.wav` matched the local files. Docker excluded corresponding sentinels in the temporary build context. No credential, signing-key contents or local database contents were printed. Evidence is in `evidence/final-security.txt` and `evidence/dockerignore-probe.log`.
- **Frontend dependencies.** `npm audit --omit=dev --json` on the locked frontend tree reported zero advisories for declared production dependencies. The complete build dependency audit reported four moderate advisories. The runtime image contains built browser assets and omits the Node/npm toolchain.

## F. Remaining blockers

1. **Verify the published revision.** The audit tested a local snapshot. Run the startup smoke check from a fresh anonymous clone of the exact revision intended for submission.
2. **Confirm the one-time form details in the signed-in organizer dashboard.** The supplied brief gives 30 November 2026 at 11:59 PM. Public snapshots show different dates, and the dashboard preview lists additional submission items. The matrix uses the supplied technical requirements. [Organizer event page](https://hackos.scaler.com/wispr/) · [Organizer dashboard](https://hackos.scaler.com/wispr/dashboard.html)

## G. Judge's startup instructions

After the tested candidate is published, use Docker Desktop or Docker Engine with Compose 2.24 or later. The first build fetches base images and dependencies. [Docker Compose optional environment files](https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/#additional-information-1)

```bash
git clone https://github.com/ayushss5/INFEREX_ASHA.git
cd INFEREX_ASHA
docker compose up --build
```

Open **http://127.0.0.1:8080/**. For scripted samples open **http://127.0.0.1:8080/?demo=1**. Review and export the saved visits at **http://127.0.0.1:8080/supervisor?demo=1**.

## H. Earlier snapshot verdict

**CONDITIONALLY READY** — the recorded local technical checks passed. Verify the exact public revision before submission.

## I. Final Round 2 release audit

### Candidate and preflight

An anonymous GitHub clone resolved the default branch `main` at `2d11f2a1bb584510b2653b4f5dfcb4e20fac2adf` and contained the README, frontend verification report and this verification document. The local working tree initially matched all 423 files byte for byte. Git showed no staged, modified or untracked files. Claude Code reported idle. Antigravity was open and, as with Claude Code, had no observed child development workload or workspace write handles. The known native application held its own SQLite database open and already used host port 8080. The audit left that application running.

The preceding `1b339f9..2d11f2a` changes contained the six-page frontend redesign, screenshots and reports. Backend code, language packs, lockfile, runtime manifests and Docker configuration were unchanged by that commit. The audit checked the final frontend report, engineering changelog, conversation and voice repair logs, the previous Docker and security reports, and the README.

The **tested final local candidate** is public base `2d11f2a` plus the three uncommitted frontend changes below. Its 423-file manifest SHA-256 before this report update is `9e4186637bf041cae1b838b47ba5a3a01eded629a70d544e40e2793ee1f51392`. The public base was also built and exercised. GitHub does not yet contain the audit fix or this report update.

### Mandatory requirements

| Requirement from the supplied Round 2 rules | Result | Independent evidence |
|---|---|---|
| Working prototype | **PASS** | Workers registered, clarified, corrected, confirmed, saved and reopened fictional visits, with supervisor review and CSV export. |
| Public GitHub repository | **PASS** | Credential helpers and prompts disabled. Anonymous clone fetched default `main` and the documented public revision. |
| Working `docker-compose.yml` | **PASS** | Default configuration resolved with no `.env`. An isolated Compose project built and started the candidate. |
| One-command startup | **PASS** | Used `docker compose up --build` with audit-only project, port, detach and health-wait options. A separate port override prevented collision with the user's native service. |
| Exposed application port | **PASS** | Default Compose resolves host 8080 to container 8080. The audit connected through host port 18087 and the AMD64 smoke check reached container port 8080 with networking disabled. |
| Actual application loads on that port | **PASS** | Chromium rendered the redesigned Bolo ASHA frontend and loaded JavaScript, CSS and fonts. |
| Main screens work without secret keys | **PASS** | All six screens loaded in Bengali, Hindi and English. The container had no configured app secrets or model cache paths. |
| Safe `.env.example` | **PASS** | Candidate scan found no known credential or recognized key pattern in the tracked example. Values are placeholders or development defaults. |
| Boots without `.env` | **PASS** | No `.env` in the source snapshot or runtime. Fresh SQLite and a mode-`0600` signing key were created automatically. |
| Approximately 300 or more original lines | **PASS** | The local candidate contains 9,267 nonblank Python and TypeScript source lines after excluding lines starting with a line-comment marker. The corresponding initial scaffold contained 67. |
| Functional prototype with live services absent | **PASS** | Explicit demos and typed rules worked. The application showed unavailable model services, offered typing, validated signed confirmation and persisted corrected records. |
| Live deployment link | **OPTIONAL** | The supplied rules mark it optional. The public organizer pages confirm Round 2 and direct participants to the round-specific details. The signed-in submission rules were unavailable for independent verification. [Organizer event page](https://hackos.scaler.com/wispr/) · [Organizer dashboard](https://hackos.scaler.com/wispr/dashboard.html) |

Source counts cover `backend/app/**/*.py` and `frontend/src/**/*.{ts,tsx}`, excluding dependencies, generated outputs, tests, binaries and lockfiles. The scaffold at `5a043bd` was committed 27 November. The branch history shows 77 reachable commits, including the core implementation and redesign through 29 November. This evidences project work during the event without attributing each line to an individual or claiming an exact count of original authorship.

### Clean Docker and browser evidence

Docker Engine 29.9.3 and Compose 5.7.1 ran from a clean source copy with isolated project and volumes. The Docker CLI used a cleared environment and separate client configuration. The source copy had no existing database, `.env`, local models, virtual environment, `node_modules` or frontend build output. Docker reused matching dependency layers and rebuilt the changed frontend inside Node 22. Python dependencies are installed inside the runtime build. Internet access is needed for an uncached build. Runtime checks passed without AI or external database services, including a separate test with networking disabled.

Native ARM64 on Apple Silicon ran the production build, browser checks and persistence tests. AMD64 built and ran under Docker Desktop emulation, serving the SPA and passing all three API smoke flows with no network. Native x86-64 and Windows remain unverified.

The final Compose project reported healthy with zero startup restarts. The retained startup log records:

```text
Application startup complete.
Uvicorn running on http://0.0.0.0:8080
GET /api/health HTTP/1.1 200 OK
```

The health response was `{"ok":true,"database":"ok"}`. The audit used the checked-in Compose configuration and an override of `127.0.0.1:18087:8080` only. Local evidence is under the audit's `evidence/` directory. Primary files are `rc-arm64-compose.log`, `rc-startup.log`, `rc-health.json`, `rc-amd64-smoke.log`, `rc-browser.log`, `rc-persistence.log`, `rc-unit.log`, `rc-playwright.log` and `rc-security.log`.

The browser captured all six pages for each language in Chromium at 1366×768 desktop and 390×844 mobile, distributed across the three languages. It checked two real registration inputs, including the required name, with no phone field. Navigation, saved records and the corrected count worked. Dashboard totals and incentive values agreed with the test records and API, the illustrative-rate disclaimer was visible, diagnostics accurately reported unavailable AI, and no critical console or page errors occurred. The microphone remains available when configured for the selected language, and the model-free recording screen exposes typing. Physical microphone testing was handled by the team. The worker register and reopened detail kept the redundant illness heading removed. My Visits retains the pre-existing visit-type summary.

Final screenshots include `screens/en-home.png`, `screens/en-registration.png`, `screens/bn-profile.png`, `screens/hi-my-visits.png`, `screens/en-incentives.png`, `screens/bn-language.png` and `screens/supervisor.png`. The screenshots and all newly saved records use fictional data.

### Multilingual flow and persistence

| Language | Typed flow and persisted outcome |
|---|---|
| Bengali | Clarified the report, kept `5 months` and PHC referral, corrected houses from 5 to 6, confirmed with `হ্যাঁ সব ঠিক আছে`, reopened and exported. |
| Hindi | Clarified the report, kept `1.5 months` and PHC referral, corrected houses from 5 to 6, confirmed with `हाँ, सब सही है।`, reopened and exported. |
| English | Clarified the report, kept `2 months` and PHC referral, corrected houses from 5 to 6, confirmed with `Yes, it is correct.`, reopened and exported. |

Each flow tested negative and yes-containing corrective replies, stale read-back rejection, an old signature attached to changed data, an unsigned save and idempotent replay. Each worker had exactly one saved visit. Supervisor detail and downloaded CSV agreed. Non-day durations were exported in `duration` with blank `duration_days`. The same workers, records, corrections, durations, referrals, confirmations and CSV rows remained after Compose restart and after container recreation on the same isolated SQLite volume.

### Regression results and audit change

- **Final:** 128 passed across 17 frontend unit-test files, TypeScript passed, production build passed on both architectures, and 16 Playwright tests passed. The separate full browser check passed in all three languages. AMD64 passed the three-language HTTP smoke test with networking disabled.
- **Historical:** Claude Code recorded 1,170 offline backend passes and 74 skips, 47 live Gemma passes, 54 confirmation cases, 42 duration cases, 124 frontend unit passes before redesign, 16 browser passes before redesign, 20 TTS passes and 27 PostgreSQL passes. Antigravity reported 128 frontend unit and 16 browser passes after redesign. This audit independently repeated the relevant frontend, Docker and API checks. The backend, model and database source were unchanged in the final audit, so the full backend, Gemma, TTS and PostgreSQL suites were not repeated.
- **Fixed and reverified:** The public Home screen said “Start speaking” with ASR unavailable. `frontend/src/asha/VisitFlow.tsx` uses the existing microphone-availability condition for idle instructions. `frontend/src/shared/copy.ts` supplies translated demo instructions. `frontend/tests/e2e/english-demo.spec.ts` verifies the demo entry and prompt. The rebuilt candidate showed typed guidance and the correct action label with no speech service. This report is the fourth modified file.

### Publication security and handoff

The local `.env` is mode `0600`, untracked and ignored. The audited Docker ignore rules exclude it and match the earlier sentinel build that excluded private environment variants. There are no staged changes. The audit searched 423 project files, 944 historical blobs and 16 final built frontend assets for both genuine values using local comparisons. The candidate, staged state, recent history and final bundle checks had zero credential matches or new recognized key patterns. The release contains no local database, patient recording, deployed secret or private agent session log. Reviewed demo fixtures and verification captures are synthetic. Format scanning is focused and does not establish the absence of unknown secret formats.

**OPEN — Awaiting teammate account-side revocation.** The old exposed credential is no longer required by Bolo ASHA. Prior remediation verified the replacement's direct read access to the gated model and tested native Hindi and Bengali transcription. The original private Claude session still contains the exposed value. No teammate account access or credential rotation occurred during this release audit. This open account issue is separate from repository publication readiness.

- **Include:** the three frontend changes and this report in the final commit. Preserve existing application source, all three language packs, demo fixtures and static assets, Compose and Dockerfiles, manifests and lockfile, startup scripts, docs and regression tests.
- **Optional evidence:** tracked screenshots and synthetic benchmark reports support the engineering records. They contribute no runtime dependency. Keep new raw audit screenshots and logs in the temporary audit directory. Large regenerated evidence and TypeScript incremental cache files are unnecessary for release.
- **Keep local:** `.env` and overrides, signing keys, actual databases and patient data, downloaded weights and audio, agent logs and private settings, virtual environments, `node_modules`, test caches, and compiled frontend output.

The README quick start correctly lists Docker and Compose, the public clone command, port 8080, the explicit demo, typed fallback, supervisor access and optional live AI. After committing and pushing the four reviewed files, use a fresh anonymous clone on the Windows laptop with Docker Desktop running and port 8080 free:

```powershell
git clone https://github.com/ayushss5/INFEREX_ASHA.git INFEREX_ASHA-round2
Set-Location .\INFEREX_ASHA-round2
git rev-parse HEAD
docker compose config --quiet
docker compose up --build
```

In another PowerShell window, run `Invoke-RestMethod http://localhost:8080/api/health` and open `http://localhost:8080/`. Try a sample visit at `http://localhost:8080/?demo=1` and open the saved record at `http://localhost:8080/supervisor?demo=1`. Compare the reported Git SHA with the final commit. Ask the teammate to revoke their exposed token separately, and confirm the exact submission form requirements on the organizer dashboard.

**READY FOR FINAL COMMIT AND PUSH.** All supplied mandatory local technical checks passed. Verify the exact final public revision after it is pushed. Windows verification, account-side revocation and final submission remain external actions.

## J. Browser speech for judges

The default Compose service runs the app only and has no configured `ASR_URL`. Its backend can still run rules and accept typed reports. The browser speech option adds a separate recognizer in that situation. A configured server ASR that supports the selected language keeps priority. Explicit scripted demo mode still offers its labelled samples.

| Approach | Assessment |
|---|---|
| Consented browser speech | Selected. It delegates recognition to the browser, requests `bn-IN`, `hi-IN`, or `en-IN`, and opens the existing transcript review. It adds no container service, model download, runtime package, app API key or GPU requirement. Locale and service availability depend on the browser and device. |
| CPU ASR container | The existing IndicConformer model is gated and the native setup documents about 2.4 GB for its initial download. A public multilingual candidate is MIT-licensed Whisper tiny in CTranslate2 format. It would require a second runtime, model download, CPU/RAM budget and separate recognition-quality and architecture checks. [AI4Bharat model](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual) · [Whisper tiny model](https://huggingface.co/Systran/faster-whisper-tiny) |
| Optional full AI Compose profile | Feasible as separately maintained opt-in wiring for model storage and service endpoints. It would need gated-model access for the existing IndicConformer and capacity for Ollama, ASR and TTS. The existing optional native setup remains documented in the README. The default Compose service is unchanged. |
| Browser spoken responses | A future opt-in option could use only voices marked `localService` and only when a matching voice is installed. Voice availability differs by device. The judge path keeps text prompts and read-back, while the existing native TTS remains available. [Web Speech synthesis specification](https://webaudio.github.io/web-speech-api/#dom-speechsynthesisvoice-localservice) |

Chrome and Chrome for Android expose Web Speech APIs in supported builds. Chrome desktop on Windows or macOS is the intended first check. Edge has a separate implementation and enterprise policy. Safari offers Siri-powered recognition on supported Apple systems. Check for an actual result on each browser and locale before relying on it. Use localhost on the Docker host, or HTTPS for remote/mobile access. The browser must allow microphone use and its online recognizer may require internet access. [Chrome Web Speech API](https://developer.chrome.com/blog/voice-driven-web-apps-introduction-to-the-web-speech-api/) · [Edge speech policy](https://learn.microsoft.com/en-us/deployedge/microsoft-edge-browser-policies/speechrecognitionenabled) · [Safari WebKit release notes](https://webkit.org/blog/11648/new-webkit-features-in-safari-14-1/) · [Secure Contexts specification](https://www.w3.org/TR/secure-contexts/#is-origin-trustworthy)

Each activation requires the user to accept the on-screen disclosure that the browser may send audio to its provider. Use fictional speech only. Bolo ASHA does not upload browser-recognition audio to its own ASR endpoint. It sends text to the existing conversation API after the user reviews and submits it. An unavailable API, rejected microphone permission, unsupported locale or failed recognition leaves typing available.

### Independent checks

- **Native browser API:** Chromium on macOS returned genuine recognizer results in all three locales in an initial simulated-microphone run, with inconsistent accuracy and repeat attempts. A separate test passed a known generated audio track to the real recognizer. English and Hindi each populated a count of 12 in the Docker rules engine. Bengali misheard the word for “house,” so the rules asked a clarification instead of guessing the count. Editing that word in review restored the expected count. The genuine-transcript Hindi and reviewed Bengali visits both accepted a typed correction to 13, signed the confirmation, saved and reopened. Tests used synthetic audio. Physical microphone reliability and native Windows, Edge, Safari and Android recognition remain to be tested.
- **Automated application flow:** 24 Playwright tests included 8 new cases with deliberately mocked browser recognition events. They covered consent before capture, the requested locale, review before sending, server ASR priority, denied microphone permission, network failure, unsupported locale and a browser without the API. The English case used the real rules API, rejected an unsigned save, corrected the age and confirmed the record. Its SQLite worker and signed visit survived container restart and recreation on the same audit volume. Existing demo and typed flows also passed.
- **Build and regression:** TypeScript, 128 frontend unit tests and 246 targeted backend tests passed. The isolated ARM64 Compose build initialized SQLite and reached healthy without `.env` or injected AI credentials. Default host/container port mapping remains 8080. The isolated audit used loopback ports 18089 and 18090 because the native app occupied 8080. Existing native ASR and TTS still reported ready. The measured ARM64 image was 322,502,838 bytes, with no new dependencies or model payload. The gzip browser JavaScript bundle grew from 118.05 kB to 119.46 kB.

### Judge and Windows check

```powershell
git clone https://github.com/ayushss5/INFEREX_ASHA.git INFEREX_ASHA-voice
Set-Location .\INFEREX_ASHA-voice
git rev-parse HEAD
docker compose up --build
```

After the browser-speech changes are published, open `http://localhost:8080/` in Chrome. In normal worker mode, select a language, register a fictional worker and start a visit. Read the disclosure, select **I agree**, allow microphone use and speak a fictional report. Confirm that the **Browser speech recognition** result is editable and reaches the conversation after **Send**. Repeat for Hindi, Bengali and English. Deny microphone permission in another browser profile and confirm typing still works. Finish a corrected, confirmed visit, reopen it and use the supervisor CSV. Read-back is text in the credential-free setup. The Windows microphone check is pending.

## K. Cloud Gemma 4 candidate

30 November 2026, IST, before deploying the gateway. The initial checkpoint used `424415e`. The pre-deployment audit checked implementation revision `2ea7efe`, which also matched GitHub `main`. See the [deployment guide](CLOUD_GEMMA_DEPLOYMENT.md) for exact Render settings, post-deployment checks, and rollback.

| Check | Status | Evidence |
|---|---|---|
| Google API model and generation contract | **PASS** for documentation | Google documents `gemma-4-26b-a4b-it`, `generateContent`, system instructions and the minimal thinking level. Gemma is absent from the structured-output support list, so the gateway requests JSON in the prompt and validates the returned draft. [Gemma API documentation](https://gemma.ai/deployment/gemini-api/) · [Structured output support](https://aistudio.google.com/docs/structured-output) |
| Standalone Render gateway | **PASS** locally | Separate Blueprint parsed. Container started as non-root on its configured port with a 0.1 CPU and 512 MB memory limit. Health worked with no key, and extraction returned a sanitized 503. Models, model runtime libraries and database clients were absent. |
| Credential-free judge startup | **PASS** locally | Clean ARM64 Compose build and Linux AMD64 build passed. The app opened and SQLite answered. The default Compose mapping is 8080. The isolated browser tests used loopback ports 18091–18093 because the native app was running on 8080. The AMD64 image booted under emulation with its network disabled. |
| Typed, scripted and network-off workflows | **PASS** | Hindi, Bengali and English typed and scripted visits exercised missing age, corrections, signed read-back, rejection of stale or unsigned confirmation, idempotent saves, reopened records, supervisor visibility and CSV. A container with no network and an HTTPS gateway configured still registered a worker and saved one signed rules-based visit. |
| HTTPS application and gateway integration | **PASS** with simulated Google | With certificate and hostname verification enabled, the app reached the real gateway container. Hindi, Bengali and English fictional visits used a simulated Google response, confirmed the expected fields, saved once, and appeared in worker and supervisor data and CSV. Browser recognition events were simulated through Chromium. Editing the transcript and opting in sent the reviewed text and the UI attributed the result to the cloud provider. |
| Faults, recovery and local persistence | **PASS** locally | Tests covered failure, timeout, invalid output, size limits, request budgets, concurrency and protected confirmation. An untrusted TLS certificate and a simulated 503 each triggered rules with the transcript intact. A later eligible request used the gateway after the supplied cooldown. Records and the signing key survived app restart and replacement on the same test volume. |
| Backend, frontend and native regressions | **PASS** | 1,096 targeted backend tests, 134 Vitest tests, TypeScript and production build, and 24 Chromium Playwright tests passed. Four real native Ollama tests passed, covering health plus Hindi, Bengali and English. The running native app reported Ollama, ASR, TTS and SQLite healthy. |
| Credentials and protected files | **PASS** for this change | The local `.env` remained ignored with mode `0600`. The clean context excluded it, and the application container received no populated Google credential. The example contains placeholders. Reachable history and the candidate had no Google-key-shaped matches. Tested runtime logs contained none of the checked fictional names, transcripts or fixture credential. Prior exposed Hugging Face credential revocation remains a separate **PENDING** check. |
| Genuine Google authentication and inference | **PASS** | Google returned HTTP 200 for the model lookup and short generation. The generation reported `gemma-4-26b-a4b-it` and completed in 1.48 s. The original English extraction took 10.45 s directly, longer than the former 9 s gateway deadline. The revised English and Bengali drafts took 4.84 s and 4.15 s directly and passed strict schema validation. |
| Hosted and fallback application workflow | **PASS** for hosted English and Bengali and Hindi rules fallback. **DEFERRED** for hosted Hindi. | English initial extraction took 4.95 s and Bengali 4.51–4.84 s. Fictional visits exercised clarification, a two-month illness, affirmative and negated referrals, count correction, signed confirmation, one saved record, worker history, supervisor CSV and restart persistence. Google intermittently returned HTTP 503 with a high-demand response. Hosted Hindi verification resumes after the gateway is deployed. |
| Fallback, recovery, native and Docker recheck | **PASS** | One app client saved Hindi and English visits using rules after genuine Google 503 responses. Its next Bengali visit succeeded through hosted Gemma after the cooldown, without restarting the client or gateway. The rules fallback now retains two-word contact names at the start of an English or Bengali clause. All three signed records survived app restart. The gateway, language, conversation and voice suites passed 248 targeted tests. Four tests passed against real native Ollama. The rebuilt credential-free Docker Compose copy remained healthy and retained its signed visit through recreation. |
| Project quota | **PARTIAL** | Google reported 503 overload during this run. No upstream 429 occurred. The gateway's own limits are two in flight, eight per rolling minute and 160 per rolling day. Active Google project limits require AI Studio access. [Gemini API rate limits](https://aistudio.google.com/docs/rate-limits) |
| Render deployment and default gateway | **READY FOR MANUAL GATEWAY DEPLOYMENT** | The Blueprint passed Render's published schema. The Linux AMD64 image ran as UID 65532 on its assigned port at 0.1 CPU and 512 MB RAM. In the credentialed local run, the container reached Google and received HTTP 503. Render egress, cold wake-up, and hosted Hindi are checks for the deployed gateway before publishing its URL as the Compose default. |
| Independent Windows and physical microphone | **PENDING** | Docker emulation and browser speech simulation supply local evidence. The independent laptop and its physical microphone need a separate check. |

Local test logs are in `/private/tmp/bolo-cloud.jIBow6/`, including `release-build.log`, `release-clean-workflow.log`, `release-tls.log`, `release-browser.log` and `release-amd64.log`. The existing application deployment configuration and native launch scripts were preserved.

### Final publication audit

- The credential file is mode `0600`, ignored, and absent from Git and its reachable history. A Docker build from a Git snapshot excluded synthetic root and nested `.env` files, the environment example, and a signing-key sentinel. Compose resolved both Google credential aliases to empty values even with the local `.env` present. The gateway image contained no Google credential in its environment metadata.
- The scoped credential scan found no configured key or recognized secret pattern in 433 publication files or 16 rebuilt frontend files. The configured Google key was absent from 15 scoped logs. The only recognized secret pattern in 1,090 reachable Git objects was the documented historical Hugging Face test fixture. Revocation of the separate Hugging Face credential previously disclosed in a local tool session remains unverified.
- Pre-publication checks passed 248 targeted regressions and the frontend production build. The clean-snapshot AMD64 container booted as UID `65532` on an assigned port with a 0.1 CPU and 512 MB limit. `/health` responded and a credential-free extraction returned a sanitized 503. The pre-publication pass made no hosted inference calls. The earlier hosted results above still apply to the same implementation revision.

## L. Deployed gateway and clean judge startup

30 November 2026, IST. **Ready for publication as a Docker-based fictional-data submission.** The standalone Render service runs `2ea7efe`. The judge candidate was built from an anonymous GitHub clone of that revision with the candidate `docker-compose.yml` applied. The Compose update is pending publication.

| Check | Observed result |
| --- | --- |
| Public HTTPS health | HTTP 200 in 0.94 s with a valid TLS connection. The response identified `bolo-gemma-gateway`, `gemma-4-26b-a4b-it`, and `configured: true`. [Deployed health](https://bolo-asha-gemma-gateway.onrender.com/health) |
| Render to Google | A public `POST /v1/extract` returned HTTP 200 in 2.72 s with a schema-valid Bengali draft, the expected village and household count, and the fixed model ID. The deployed gateway's generation path calls the Google API before returning a validated draft. |
| Standard judge startup | `docker compose up --build` built and served the app at port 8080 from the clean clone with the candidate Compose file, an otherwise empty process environment apart from `PATH`, and no `.env`, populated model-service credentials, or Ollama dependency. The API and SQLite passed health checks. An explicit empty URL and a custom HTTPS override resolved correctly. |
| Hosted English | 5.51 s for initial extraction through Docker. The app clarified age and retained the reported illness duration and referral. |
| Hosted Bengali | 4.20 s for initial extraction through Docker. The app clarified duration, referral, and destination. |
| Hosted Hindi | 4.67 s for initial extraction through Docker on a follow-up fixture. The app clarified referral, destination, and age. An earlier Hindi draft failed schema validation and fell back to rules. |
| Confirmation and persistence | The three hosted workflows and three rules workflows verified their expected fields, preserved two months as the duration, and corrected the household count. Unsigned saves and stale read-backs were rejected. Each fresh signed confirmation saved once, duplicate requests produced no additional record, and all six visits remained visible in history after Docker restart. Supervisor CSV included the expected duration. The same signing key remained on the original volume. |
| Real failures and recovery | Public probes observed intermittent HTTP 503 with `Retry-After: 10`. The running Docker backend used rules after temporary upstream failure and recovered to hosted Bengali on a later eligible request without restarting. An isolated image with networking disabled also completed a signed rules visit. |
| Bounded timeout | Controlled transport stalls measured 20.01 s before the gateway returned sanitized HTTP 504 and 24.02 s before the app fell back. The next app request skipped the gateway while cooling down. These were injected stalls at the configured deadlines. |
| Regression and voice | 248 targeted backend tests, four native Ollama tests, and eight Chromium browser-speech tests passed. Browser tests used simulated recognition events and verified consent, transcript review, typing fallback and ASR priority. |
| Security | The publication tree, frontend assets, and scoped logs contained no configured Google key. The only recognized secret pattern in reachable Git history was the documented test fixture. `.env` remains ignored, untracked, and mode `0600`. The judge image contains no `.env` and its runtime has no populated Google or model-service key. The deployed gateway rejected `fictional: false` with HTTP 422 and served no interactive API docs. Revocation of the separately exposed local Hugging Face token remains unverified. |

Hosting remains best effort. Render Free cold wake-up and an independent Windows physical microphone remain unmeasured in this pass. The public Render endpoint serves the inference gateway. Judges run the application on their own machine. Use fictional reports for adult evaluation in supported regions. Signed-in organizer requirements were unavailable for independent verification. [Render Free](https://render.com/docs/free) · [Google API terms](https://aistudio.google.com/docs/terms) · [Organizer dashboard](https://hackos.scaler.com/wispr/dashboard.html)

## M. Cross-browser and household acceptance

30 November 2026, IST. Before changes, the Docker API accepted a signed save for a fictional report containing only a village and household count. The planner considered the two visit-level fields and the required fields of existing entries. No illness entry meant no illness questions. Native extraction could supply an illness entry from a richer report, which explains the different observed flow. The same validation now runs after hosted Gemma, native Ollama, and deterministic extraction. A general household draft with no illness case asks about illness. A yes opens the illness checklist and a referral destination is conditional on a referral. An explicit unknown stays unknown and flags the record for review. A client cannot obtain a new confirmation or save an older unsigned or still-questionable draft through the API. Previously stored records retain their original digest and signing compatibility.

The reported Safari message was a catch-all for a service error, a failure to capture, or capture ending without a final transcript. A browser-service network error reproduced that exact message in the old Docker UI. The original Safari device error code was unavailable. The revised UI distinguishes errors, uses the same opt-in and transcript review, and allows a short grace period for a final result after capture ends. Stock Docker keeps the native sidecars optional. Browser recognition still requires a browser service supporting the selected locale. Device dictation uses the editable text field when present on the operating system. A universal integrated transcript service would require a model download or a configured recognizer. This change uses the existing native backend and adds a MediaRecorder-to-PCM capture path for browsers without AudioWorklet. On-device playback requires a matching voice the browser marks local; the app never selects a remote synthesis voice. [Web Speech API](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition) · [Safari speech implementation](https://webkit.org/blog/11648/new-webkit-features-in-safari-14-1/) · [Microphone security and permissions](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia) · [Local voice indicator](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisVoice/localService)

### Hosted Gemma and diagnostics

- Render `/health` returned HTTP 200 in 0.97 s. Public inference returned schema-valid Hindi and Bengali drafts. An English probe returned HTTP 502 because the deployed gateway rejected the model's draft. A separate direct Google request returned a schema-valid English draft in 3.80 s. The Docker frontend observed real temporary upstream failure, displayed rules fallback, and showed hosted English recovery on a later opted-in report. The backend was not restarted between those attempts.
- Genuine hosted starts in the rebuilt Docker app took 5.93 s in English, 4.20 s in Bengali, and 2.59 s in Hindi. Bengali and Hindi began with a count-only report and traversed the full illness questions. English began with a reported illness missing duration and referral. These visits checked corrections, signed confirmation, duplicate saves and CSV. The three-language forced-503 and hosted-contract regressions start from the same incomplete household fixtures.
- Diagnostics show absent optional native sidecars separately from browser capabilities and observed results. A configured sidecar failure remains visible. The app reports sanitized gateway failures and distinguishes cooldown from an eligible retry. Prior controlled tests measured the 20 s gateway and 24 s app limits. No production quota was inferred from a 502 or 503. The gateway caps two concurrent requests, eight per minute and 160 per day. Render Free can sleep after 15 idle minutes and Render describes about one minute to wake. The deployment probe was warm. [Google rate limits](https://aistudio.google.com/docs/rate-limits) · [Render Free](https://render.com/docs/free)

### Final local checks

| Environment | Result |
| --- | --- |
| Playwright Chromium and WebKit on macOS | 16 checks passed in each engine against the rebuilt Docker app at phone-width viewports. |
| Playwright Firefox in the official Linux image | 16 checks passed against the same Docker app. The macOS Gecko runner exited before opening the page because it could not load its profile. |
| Browser automation scope | Included simulated speech recognition and synthesis-service events, actual MediaRecorder encoding of synthetic audio to mono 16 kHz PCM, all three typed household flows, HTTP failure and single offline-save sync, and reopening the cached shell. Synthetic Firefox media and permission preferences are confined to the test runner. |
| Application regressions | 1,101 API, engine and provider checks passed, followed by 37 focused reruns after the last backend diagnostic adjustment. A separate 45 storage, incentives and production checks and 134 frontend unit checks passed. Four tests passed with real native Ollama. |
| Persistence and credential isolation | All three hosted visits remained complete after rebuilding the Docker app on the original test volume. The container had no `.env` or populated Google, Hugging Face, ASR or TTS credentials. The gateway configuration, Docker startup and native sidecars were unchanged. |

Physical microphone and audible playback tests were unavailable for branded Chrome, Safari, Edge, Firefox and Samsung Internet, and for Windows, Android and iOS devices. Playwright engines do not establish vendor speech-service support. The actual headless Chromium and WebKit environments detected recognition and capture APIs but reported zero matching local voices for English, Hindi and Bengali. This proves neither physical transcription nor audible playback. Phone testing needs HTTPS for direct browser recording. Render Free reliability remains best effort.

## N. Microphone repair and final judge build

30 November 2026, IST. Safari on macOS showed "No clear speech was recognised. Try speaking again or enter a reply." in the Docker app (`http://127.0.0.1:18094/`).

### How voice works in the judge's Docker app

The default Compose setup configures no server speech recognition, so `stt.live` is false and the native-ASR microphone button is hidden. The only voice input is the **browser's Web Speech API** (`frontend/src/asha/BrowserSpeech.tsx`), behind a consent button.

The MediaRecorder path in `lib/audio/recorder.ts` records audio for the native ASR service only. Without that service, recorded audio has no transcriber.

### Cause

Both points are confirmed in WebKit's source (`Source/WebCore/Modules/speech/cocoa/WebSpeechRecognizerTask.mm`, main branch) and in our code:

- **The final result could be dropped.** Recognition ran with `continuous = false` and `interimResults = false`. In that mode WebKit sends a final result only after the page calls `stop()`. It drops that final result when Apple's task has already completed (`!_doMultipleRecognitions && task.state == Completed`). With interim results off, the page then received nothing.
- **Our own timers discarded results.** The app ended an attempt 750 ms after `end`, or 2.5 s after Stop, by calling `abort()`. WebKit never delivers a final result after an abort.

Either way the message was "No clear speech". Which of these occurred on the tested Mac was not recorded. The old tests could not catch it, because their mock returned a final result as soon as listening started.

The consent button and its messages were squeezed into one row because `.input-note` is a horizontal flex container.

### Change

- **Continuous recognition with interim results.** The words heard appear live, a pause or Stop ends the attempt with a graceful `stop()`, and the app waits up to 3–6 s for the final result. Words already heard are never discarded: on an error, a timeout or a missing final result, they go to transcript review.
- **Real errors are still shown and handled.** `not-allowed`, `language-not-supported`, `network`, `audio-capture` and `no-speech` each have their own message.
- **A technical-details line after a failure.** It lists event names, timings and character counts, never words.
- **A stacked layout** for the consent button and its messages.

No new dependency, no backend change. Bengali keeps its button wherever the browser offers the API.

### Evidence

| Kind | Result |
|---|---|
| Simulated recognition events: engine models from WebKit's code (final only after Stop, dropped final, final 2.6 s after Stop) and from Chrome, silence, errors, Bengali, and a complete Hindi and English visit by voice through illness, referral, read-back and signed save | Speech specs, Chromium 23/23 and WebKit 23/23. Firefox (official Linux image, injected engine) 19/19 before the last 4 tests were added. The old build fails the WebKit-model cases: no transcript. |
| Unit and type checks | vitest 134/134, `tsc` clean. Backend suite 1209 passed, 74 skipped (live and PostgreSQL-only). |
| Standard judge build | A clean copy (437 files, no `.env`) ran `docker compose up --build` with the unmodified Compose file, healthy on 0.0.0.0:8080. The served bundle contains the fix. A minimal browser acceptance against that container passed: WebKit 5/5, Chromium 2/2. The volume was then reset, leaving only the 12 seeded synthetic demo visits. |
| Credential audit | No secret-shaped string in the 437 candidate files or the served bundle. In the container, `GEMINI_API_KEY`, `GOOGLE_API_KEY` and `CONFIRMATION_SECRET` are empty, there is no `.env`, and `GPG_KEY` is the Python base image's public key ID. The local `.env` is untracked, ignored and mode 600. Nothing staged. |
| **Physical microphone** | **Not performed by the engineer.** On this Mac only Safari is installed, and input and output are both EarPods. Requires the manual test below. |

Apple's recognizer on this Mac (macOS 27.0.1, `SFSpeechRecognizer.supportedLocales()`) lists `en-IN` and `hi-IN` as on-device and has no Bengali locale. This is a capability listing, not a Safari test: Bengali in Safari is left to a manual test, and the app reports the browser's own error if it fails.

### Browser and language support in the Docker app

| Browser | Voice input | Status |
|---|---|---|
| Chrome, Edge (desktop and Android) | Web Speech API, the vendor's online service; en-IN, hi-IN, bn-IN | Code path tested with simulated events only |
| Safari (macOS) and iOS browsers | Apple's speech service; English and Hindi listed on-device on the tested Mac | Physical test pending |
| Firefox | No Web Speech recognition: the consent button is hidden; typing and device dictation remain | — |
| Samsung Internet | Depends on the browser's API support | Not verified |

Every browser needs a secure origin: `localhost` or `127.0.0.1` for the Docker app, and HTTPS for a phone.

Universal voice input in every browser would need a transcription service (server or in-browser model). That is outside this change.

### Manual test (required before recording)

1. Open `http://localhost:8080/` in Safari, register a fictional worker, choose English and tap **Start visit**.
2. Tap **I agree — speak with the browser**, and allow the microphone (and Speech Recognition, if macOS asks).
3. Say "Today I visited three houses in Newtown." The words should appear while you speak. After a short pause the transcript should open for review; tap **Send**.
4. Answer the illness, duration and referral questions the same way, then say "Yes, everything is correct." and confirm the visit saves.
5. Repeat in Hindi, then try Bengali.
6. If a step fails, open **Technical details** under the message and note the line: it shows where recognition stopped, without any words.
