# Speech-recognition sidecar (optional)

Live speech-to-text for **Hindi, Bengali and Tamil** with AI4Bharat
[IndicConformer 600M multilingual](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual)
(MIT licence, gated on Hugging Face). English is not covered by this model, so English stays typed or scripted.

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
   whenever `/health` reports the model as loaded. Otherwise it keeps scripted speech.

A sidecar bound to 127.0.0.1 is reachable from containers through `host.docker.internal` on Docker Desktop for Mac
(the same way Ollama is). On Linux
Docker Engine, containers reach the host through the bridge gateway, so bind `--host 0.0.0.0` and firewall the
port instead.

## API

| Endpoint | Request | Response |
|---|---|---|
| `GET /health` | | `200 {"ok", "model", "languages": ["hi","bn","ta"], "loaded", "detail", "device"}`. `ok` is false only when loading failed, and `detail` then says why (no token, terms not accepted, download failed, missing package) |
| `POST /transcribe` | multipart: `audio` (WAV), `lang` (`hi`/`bn`/`ta`), optional `decoder` (`ctc`/`rnnt`) | `200 {"text", "lang", "seconds"}`, where `seconds` is the duration of the audio received |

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

## What is and isn't verified

The model call matches the model card and the model's own remote code (`model_onnx.py`). That code takes a
`(1, samples)` float tensor of 16 kHz mono audio, a language code and `"ctc"` or `"rnnt"`, and returns text.
It picks CUDA if available, otherwise CPU. On a Mac that means ONNX Runtime on the CPU (the upstream code has
no MPS path), and it needs roughly 3 GB of RAM.

The tests replace the model with a fake, so nothing is downloaded. They cover validation, the 422/503 paths
and the response shape. Real transcription quality and latency on a Mac have **not** been measured in this
repository.

## Tests

```sh
pip install -r asr/requirements-dev.txt
python -m pytest asr/tests
```

The tests need no token and no download. In an environment without torch (for example
`pip install fastapi python-multipart numpy pytest httpx`), the few torch-only tests are skipped.
