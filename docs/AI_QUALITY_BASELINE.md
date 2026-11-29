# Bolo ASHA AI quality baseline

The baseline used checkout `78a057a`, before changing the application. The running services were Whisper Turbo on CPU, IndicConformer CTC on CPU, Gemma 4 `gemma4:latest` through local Ollama, and AI4Bharat Indic-TTS on MPS. The app used a local SQLite database. Workflow runs used a separate disposable file. Ollama was already loaded before the extraction benchmark.

## Speech baseline

| Fictional cohort | Returned / clips | WER | CER | Critical phrase examples | HTTP p50 | Median RTF |
|---|---:|---:|---:|---|---:|---:|
| English | 21/21 | 7.38% | 4.71% | Names 3/5, ages 3/3, negation 7/8 | 5.00 s | 1.181 |
| Hindi | 4/4 | 6.52% | 0.66% | Number 3/3, negation 2/2, terminology 3/5 | 401 ms | 0.082 |
| Bengali | 4/4 | 50.00% | 19.05% | Number 3/3, negation 2/2, name 0/1 | 383 ms | 0.060 |
| Hindi–English | 2/2 | 46.15% | 25.84% | Name 1/1, negated symptom phrase 0/1 | 421 ms | 0.097 |
| Bengali–English | 2/2 | 75.00% | 38.82% | Name 0/1, negated symptom phrase 0/1 | 411 ms | 0.060 |

English p95 was 6.35 s. The other cohorts are too small for a useful p95, and none supports p99. The application explicitly routes the worker's language selection. The evaluation checks the responding provider. It has no speech-based language-classification metric.

Audio uses the local Indic-TTS voices with fixed rate and noise on selected English clips. The WER and CER denominator includes nonresponses as deletions, and exact phrase groups include only explicitly annotated examples. Code-mixed WER measures orthographic matches against the requested written stimulus. Transliteration and TTS mispronunciation both contribute to it. These are synthetic speech results. No suitable public, consenting human, or ASHA field corpus was included. [Per-clip baseline](../benchmark/results/quality/stt-baseline.json)

## Extraction and conversation baseline

| Measurement | Baseline |
|---|---:|
| Real Gemma schema-valid responses | 20/20 |
| Confirmed-field precision / recall / F1 | 100% / 95.41% / 97.65% |
| Raw unsupported values | 2 of 111 proposed |
| Unsupported values confirmed | 0 of 104 confirmed |
| Age / patient name / relationship | 4/4, 15/15, 14/14 |
| Vaccine | 4/6 |
| Labelled next question | 5/5 |
| Warm extraction p50 / p95 | 8.39 s / 14.42 s |
| Validation p50 / planner p50 | 9.85 ms / 0.11 ms |
| Full API workflows persisted after restart | 3/3 |
| Explicit age answer p50 | 3.40 s |
| Visit database insert p50 | 17.70 ms |

One known person or household relation was matched before scoring its clinical fields. A slot counts as correct only if the model value matches and the server confirmed it. Three legacy labels call for zero households despite containing a reported visit event. The application deliberately held those counts for clarification. Including the legacy labels gives the raw recall above. On 106 actionable values, 104 were confirmed. The model emitted the Bengali vaccine values correctly, but the original evidence check rejected the genitive variants in “পোলিওর” and “হামের টিকা”. [Field-level data](../benchmark/results/quality/extract-baseline.json) · [Workflow timings](../benchmark/results/quality/workflow-baseline.json)

Before optimization, 536 backend, 104 frontend, and 81 ASR tests passed. PostgreSQL and real-model tests were opt-in in the backend suite. Chromium passed 15 of 16 browser tests, with the dynamic post-save stamp failing an accessibility contrast check. Browser PCM preprocessing is measured separately with 21 warm trials for each duration and sample rate. [PCM baseline](../benchmark/results/quality/audio-prep-baseline.json)
