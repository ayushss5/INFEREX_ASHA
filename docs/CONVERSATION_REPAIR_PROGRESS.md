# Bolo ASHA conversation repair

## Reproduction

The original English recording transcript produced a confirmed household count, village, contact name, age and reported symptom. The initial Ollama schema omitted `self` from relationship choices, so the planner asked who was unwell. Real Gemma inferred `self` on the reply “Priyanshu saha” and quoted that reply. Validation accepted only a literal relationship term as evidence, and the planner repeated the question. The turn prompt also lacked the original report and wording of the question. The synthetic, pre-fix Ollama prompts and responses were captured locally in `/tmp/bolo-gemma-trace-before.json`.

## Changes

- Live extraction and interpretation use separate schemas and include bounded conversation history and the question being answered.
- The backend resolves exact contextual identity replies and explicit named English pronoun references. Near-match full names require confirmation, and repeated unclear identity replies lead to choices and manual entry.
- Evidence validation checks negation in the underlying utterance. Unambiguous age replacements require the old age and a unique patient. The save still requires a fresh signed read-back.
- Read-back labels symptoms as worker-reported. The referral question allows an explicit no, which is recorded without a referral incentive. Live TTS and explicit demo clips use distinct requests. Service status distinguishes availability from observed operations and microphone permission.
- An illness report with one named encounter no longer generates a redundant home-visit row for that patient. The full affirmation “Yes, that's correct” uses the same signed confirmation as “Yes.”

## Files and ownership

- The lead integrated `backend/app/engine/{identity,turn,validate,planner}.py`, `backend/app/api/voice.py`, `backend/app/{schemas,incentives}.py`, language packs, and the worker's identity and referral controls.
- The model investigation updated `backend/app/providers/extract_ollama.py` and its provider tests. The speech investigation updated `frontend/src/asha/{AshaApp,VisitFlow,SpeechControl,ServiceStatus}.tsx`, `frontend/src/lib/api.ts`, `frontend/vite.config.ts` and the corresponding frontend tests. QA added `backend/tests/api/test_contextual_identity.py` and verified the exact browser flow using local model services.
- The real-model regression entry point is `backend/tests/live/test_gemma_live.py`. The explicitly selected demo and live speech paths are covered by `backend/tests/api/test_speech_output.py`.

## Verification

- The backend suite passed 499 cases with 49 opt-in cases skipped (22 live Ollama and 27 PostgreSQL). The isolated contextual matrix covers code-mixed replies, relatives, negation, uncertain answers and signed correction and persistence checks. ASR passed all 78 cases, frontend unit tests passed all 84 cases, and Playwright passed all 16 browser regressions.
- A Chromium run of the exact typed English interaction used real Gemma and AI4Bharat speech output. Identity and age were grounded, the spelling had a focused confirmation, the age was corrected to 22, and the visit appeared once in My Visits and the supervisor dashboard across a restart.
- Hindi and Bengali completed Chromium capture with fictional WAV input, real IndicConformer, Gemma, AI4Bharat speech output, confirmation and disposable SQLite persistence across an API restart. Bengali transcription in that fixture needed editing. English tested faster-whisper capture and opening playback. A follow-up browser run verifies the full path from spoken English through saving.
- The initial real-Gemma suite passed 19 of 20 cases. The failure exposed a missing Hindi reflexive form in the identity resolver. That case passed after repair, as did the two new live English identity cases. Physical microphone and audible playback require a manual check in Safari.
