# Bolo ASHA hackathon submission verification

29 November 2026, IST · Scaler × Wispr Flow Round 2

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

## H. Final verdict

**CONDITIONALLY READY** — the recorded local technical checks passed. Verify the exact public revision before submission.
