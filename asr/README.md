# Speech-recognition sidecar (optional)

Live speech-to-text for **Hindi, Bengali and Tamil** with AI4Bharat
[IndicConformer 600M multilingual](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual)
(MIT licence, gated on Hugging Face). The same service routes English to a separately cached Whisper checkpoint.

This is **not** part of the demo Docker image. `docker compose up` works without it, without keys and without
any model download. With `ASR_URL` unset the app uses scripted speech. You run the sidecar yourself, natively
on the host (a Mac with Apple Silicon is the target), and point the app at it.

## Set it up

1. **Accept the model's terms.** Sign in to Hugging Face (a free account is enough), open
   <https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual> and accept the conditions.
2. **Create a read token** at <https://huggingface.co/settings/tokens> ("Read" access is enough).
3. **Put the token in `.env`** at the repository root (copy `.env.example` if you have no `.env` yet):

   ```sh
   HF_TOKEN=hf_...            # read only by this sidecar; the app container never uses it
   ASR_URL=http://host.docker.internal:8765
   ```

   `.env` is git-ignored. Never commit it, and never paste the token into an issue or a log.
4. **Install** (Python 3.12, from the repository root):

   ```sh
   python3.12 -m venv asr/.venv
   source asr/.venv/bin/activate
   pip install -r asr/requirements.txt
   ```

5. **Run it** from the repository root:

   ```sh
   uvicorn asr.server:app --host 127.0.0.1 --port 8765 --env-file .env
   ```

   The model loads in the background. **The first run downloads about 2.4 GB** into the Hugging Face cache
   (`~/.cache/huggingface`, or `HF_HOME`). `GET http://127.0.0.1:8765/health` shows `"loaded": false` and
   `"detail": "model is loading…"` until the model is ready. Later starts load from the cache.
6. **Start (or restart) the app** with `docker compose up`. With `ASR_URL` set, the backend uses the sidecar
   whenever `/health` reports the model as loaded. Otherwise live mode offers typing and reports that speech recognition is unavailable.

A sidecar bound to 127.0.0.1 is reachable from containers through `host.docker.internal` on Docker Desktop for Mac
(the same way Ollama is). On Linux
Docker Engine, containers reach the host through the bridge gateway, so bind `--host 0.0.0.0` and firewall the
port instead.

## Enable English

Install the optional runtime in the sidecar environment and cache the public, MIT-licensed
[Whisper large-v3-turbo conversion](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo)
(about 1.5 GiB). Model setup needs an initial download. English transcription runs locally and
loads the pinned revision from disk.

```sh
uv pip install --python asr/.venv/bin/python -r asr/requirements-english.txt
HF_HUB_DISABLE_IMPLICIT_TOKEN=1 asr/.venv/bin/hf download \
  mobiuslabsgmbh/faster-whisper-large-v3-turbo \
  --revision 0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf
scripts/run-asr.sh
```

For a venv with pip, the equivalent install is `asr/.venv/bin/python -m pip install -r asr/requirements-english.txt`.
The app enables the English microphone when `GET /health` lists `en`. An unavailable English checkpoint
is reported separately, so Hindi and Bengali remain available. Review the transcript before sending it,
especially names, numbers and negations.

## API

| Endpoint | Request | Response |
|---|---|---|
| `GET /health` | | Returns loaded languages, IndicConformer revision and decoder, and separate English model readiness and failure detail. |
| `POST /transcribe` | multipart: `audio` (WAV), `lang` (`hi`/`bn`/`ta`/`en`), optional IndicConformer `decoder` (`ctc`/`rnnt`) | `200 {"text", "lang", "seconds"}`, where `seconds` is the duration of the audio received. An empty English result asks for a new recording through the main API. |

Errors: `422` unsupported language or decoder (and nothing else, so the backend can read 422 as "language not
supported"). `400` missing fields, or audio that is not PCM WAV, is empty, is shorter than 0.1 s or is longer
than 30 s. `413` upload over 2 MB. `503` model not loaded, with the reason. `500` model failure.

Audio is any PCM WAV. The browser already sends 16 kHz mono 16-bit. Stereo is averaged to mono, and other
sample rates are resampled to 16 kHz. Requests go through the model one at a time.

**Privacy:** audio is processed in memory and never stored. Transcripts and audio are never logged; the log
line for a request has only duration, language, decoder and timing.

## Settings (environment)

| Variable | Default | Meaning |
|---|---|---|
| `HF_TOKEN` | unset | Hugging Face read token for the gated download. If unset, a `huggingface-cli login` token is used if there is one |
| `ASR_DECODER` | `ctc` | Default decoding: `ctc` (one pass, fast) or `rnnt` (step-by-step transducer search, slower) |
| `ASR_MODEL_REVISION` | pinned commit | Revision of the model's remote code that `trust_remote_code` runs. The default is the reviewed commit `2a77d305…`. Set `main` to follow upstream |

## IndicConformer runtime

The model call matches the model card and the model's own remote code (`model_onnx.py`). That code takes a
`(1, samples)` float tensor of 16 kHz mono audio, a language code and `"ctc"` or `"rnnt"`, and returns text.
It picks CUDA if available, otherwise CPU. On a Mac that means ONNX Runtime on the CPU (the upstream code has
no MPS path), and it needs roughly 3 GB of RAM.

## English benchmark

The benchmark uses 16 fictional visit statements, including names, family relationships, symptom durations,
negations and corrections. It supports the Indian-English Indic-TTS voice and macOS's Indian-English Aman voice.
It adds speed variants and 15 dB seeded noise, then reports normalized WER/CER, number accuracy, negation and
critical phrase checks, and latency. Spelling variants and spoken/written numbers are normalized for scoring only.
WER and CER are calculated on returned transcripts, with coverage reported separately.

```sh
asr/.venv/bin/python -m asr.benchmark_english /tmp/bolo-indic-english --prepare
asr/.venv/bin/python -m asr.benchmark_english /tmp/bolo-aman-english --prepare --say-voice Aman
asr/.venv/bin/python -m asr.benchmark_english /tmp/bolo-indic-english --backend http://127.0.0.1:8080
asr/.venv/bin/python -m asr.benchmark_english /tmp/bolo-aman-english --backend http://127.0.0.1:8080
```

For a cached model comparison, replace `--backend http://127.0.0.1:8080` with `--model base.en`,
`--model small.en`, or `--model turbo`. The fixture corpus contains synthetic voices only.

### Results from the local CPU run

| Voice and recognizer | Transcripts | WER | CER | Exact number sequences | Exact negated phrases | Critical phrases | Median / p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Indic-TTS, previous live endpoint | 0/16 | — | — | — | — | — | — |
| Indic-TTS, Whisper Turbo via FastAPI | 16/16 | 10.16% | 6.06% | 9/9 | 5/7 | 33/48 | 5.35 s / 7.80 s |
| macOS Aman, Whisper Turbo via FastAPI | 16/16 | 1.07% | 0.56% | 9/9 | 7/7 | 46/48 | 6.28 s / 7.21 s |

Every old English request returned HTTP 422. Turbo preserved all six negation cue sequences in each set.
The Indic-TTS short recording of “No fever” returned “NO FAVOR”. Keep symptom wording, names, and
negation under review before submitting a transcript. Human microphone recordings were outside this benchmark.

In the direct-model selection run with the Indic-TTS fixtures, base.en scored 14.44% WER and 2/7 exact
negated phrases at a 0.38 s median, small.en scored 12.30% and 3/7 at 1.12 s, and Turbo scored
10.16% and 5/7 at 5.11 s. Peak process RSS was about 0.48, 0.89, and 1.88 GiB, respectively.

### Field vocabulary (28 Nov 2026)

Five sentences with field abbreviations were added (PHC, CHC, ANM, ORS, a village name); the scorer treats "P.H.C.",
"P H C" and "PHC" as one word. Whisper then received the field words as `hotwords` (`asr/english.py`,
`FIELD_VOCABULARY`), which bias spelling without being echoed back as speech. Same 21 synthetic cases, through the
FastAPI endpoint:

| Voice | WER before → after | Critical phrases | Negated phrases | Number sequences | Median |
|---|---:|---:|---:|---:|---:|
| macOS Tara (en-IN) | 4.10% → 3.28% | 58 → 59 / 64 | 8 / 8 → 8 / 8 | 12 / 12 | 5.3 s |
| macOS Rishi (en-IN) | 2.46% → 2.05% | 58 → 59 / 64 | 8 / 8 → 8 / 8 | 12 / 12 | 5.8 s |
| Indic-TTS English voice | 11.07% → 8.20% | 44 → 49 / 64 | 6 / 8 → 7 / 8 | 12 / 12 | 5.7 s |

"ANM" (heard as "A&M") is now right for every voice. "ORS" is still misheard for one voice ("ores"), and the
Indic-TTS English voice's "fever" is still heard as "favor" in some sentences.

### Browser resampling (28 Nov 2026)

Browsers capture at 44.1 or 48 kHz; the app downsamples to 16 kHz before upload. 19 Hindi and Bengali clips were
upsampled to the browser rate and downsampled two ways, then transcribed by IndicConformer and compared with the clean
16 kHz file. At 44.1 kHz (this Mac's Chrome) the old box average changed the transcript in 8 of 19 clips (inserted
syllables, doubled vowel signs such as "যেে"); a windowed-sinc resampler changed 1 of 19. At 48 kHz the figures were
3 and 1. The frontend now uses a windowed-sinc resampler (`frontend/src/lib/audio/wav.ts`); in the browser, the
Hindi report that had become "बालह घर" is transcribed "बारह घर" again.

## Tests

```sh
pip install -r asr/requirements-dev.txt
python -m pytest asr/tests
```

The tests need no token and no download. In an environment without torch (for example
`pip install fastapi python-multipart numpy pytest httpx`), the few torch-only tests are skipped.
