# Speech recognition evaluation

## Reproduce

Run the local app, its ASR sidecar, and its TTS sidecar. Use the same generated WAVs for every comparison. The runner records a SHA-256 for each audio input, the transcript returned by the provider, per-case latency and exact critical-phrase checks.

```bash
asr/.venv/bin/python -m asr.benchmark_quality /tmp/bolo-quality-fixtures \
  --prepare --url http://127.0.0.1:8080 --out /tmp/stt.json
asr/.venv/bin/python -m asr.benchmark_quality /tmp/bolo-quality-fixtures \
  --url http://127.0.0.1:8765 --sidecar --decoder rnnt \
  --group hi --group bn --group hi-en --group bn-en --out /tmp/rnnt.json
asr/.venv/bin/python -m asr.benchmark_whisper_profiles /tmp/bolo-quality-fixtures --out /tmp/whisper-screen.json
node benchmark/quality_audio_prep.mjs
node benchmark/quality_upload.mjs
```

## Decoder and preprocessing experiments

- **IndicConformer.** RNNT reduced Bengali WER from 50.0% to 47.2% and Hindi–English WER from 46.2% to 26.9% on the small local screen. The Hindi negation checks fell from 2/2 to 1/2, and Bengali–English still missed its negated symptom phrase. The current CTC route remains selected. [CTC cases](../benchmark/results/quality/indic-ctc.json) · [RNNT cases](../benchmark/results/quality/indic-rnnt.json)
- **Whisper.** On the same eight English audio inputs, beam 3 and the default beam 5 produced identical transcriptions and 8.57% WER. Medians were 5.98 s and 6.14 s. The narrow timing difference was insufficient evidence to change the default. Adding “fever” as a hotword still produced “NO FAVOR” and altered another medical phrase. The current decoder and vocabulary remain. [Whisper screen](../benchmark/results/quality/whisper-profile-screen.json)
- **Browser PCM.** Moving bounds checks outside each sinc inner loop kept all six output WAVs byte-identical. At 44.1 kHz, a six-second input improved from 54.31 to 17.12 ms p50, with p95 moving from 57.60 to 17.88 ms. At 48 kHz the corresponding medians were 54.59 to 16.72 ms. These timings use the same JavaScript functions in Node, independently of microphone hardware and browser scheduling. [Baseline](../benchmark/results/quality/audio-prep-baseline.json) · [Final](../benchmark/results/quality/audio-prep-final.json)
- **Review cues.** The repeated “no favor” and “has a favour” outputs receive an advisory cue using the provider's exact wording. The editor displays the raw recognized text, including its negation. Only the worker can change what is submitted. The current application records the submitted text and labels an edit as typed. It does not persist a second, unreviewed patient transcript.

## Interpretation

All 33 WAV hashes and all 33 returned transcripts were identical in the baseline and final runs. WER, CER, and each annotated critical phrase count therefore stayed the same. The three review cues were attached to “NO FAVOR”, “has a favour”, and “had a favor”.

| Cohort | WER before / after | CER before / after | HTTP p50 before / after |
|---|---:|---:|---:|
| English | 7.38% / 7.38% | 4.71% / 4.71% | 5.00 s / 5.76 s |
| Hindi | 6.52% / 6.52% | 0.66% / 0.66% | 401 / 695 ms |
| Bengali | 50.00% / 50.00% | 19.05% / 19.05% | 383 / 419 ms |
| Hindi–English | 46.15% / 46.15% | 25.84% / 25.84% | 421 / 340 ms |
| Bengali–English | 75.00% / 75.00% | 38.82% / 38.82% | 411 / 528 ms |

English HTTP p95 was 6.35 s before and 6.05 s after. The other HTTP cohorts have too few cases for a useful tail estimate. No model recognition speed gain is attributed to the review cue. [Final transcripts and timings](../benchmark/results/quality/stt-final.json)

The recordings are fictional and locally generated. The English cold local model constructor took 2.16 s and first short inference took 5.86 s in the profiling process. Those timings come from one initialization. Its peak process RSS was about 2,006 MiB. IndicConformer loaded from cached files in about 8 seconds on CPU, and TTS ran on MPS. Ollama showed Gemma resident at 3.3 GB with 100% GPU placement and a 4,096-token context on the 16 GiB host. These are component observations rather than total unified-memory or production measurements.

The sidecar exposes PCM preparation, model-queue, and inference timing in `Server-Timing`. The web endpoint exposes the sidecar round trip and review post-processing. The final direct PCM preparation p50 was 0.18 ms for Hindi and 0.33 ms for Bengali. Their model p50s were 466 and 421 ms. The speech runner records whole HTTP timing separately. Loopback measurements include multipart handling and transport. They do not isolate a real mobile network's upload time. Code-mixed benchmark failures remain outside any field-accuracy claim. [Direct timings](../benchmark/results/quality/stt-sidecar-timing.json)

Chromium's local request-send interval was 0.44 ms p50 and 0.65 ms p95 for six seconds of PCM. A 30-second upload measured 1.49 ms p50 and 2.28 ms p95. Each size was sent 21 times. Silent files exercise the real upload path and are rejected before inference. These figures describe the local browser's send interval. [Upload results](../benchmark/results/quality/browser-upload.json)
