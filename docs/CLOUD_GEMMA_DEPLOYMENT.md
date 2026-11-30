# Cloud Gemma 4 deployment

## Application and model

The browser sends the reviewed transcript to the local application API. When the worker opts in for a fictional visit, the local API calls the Render gateway over HTTPS. The gateway creates the instruction and calls Google's `v1beta/models/gemma-4-26b-a4b-it:generateContent`. The local API checks evidence, resolves the conversation, signs the read-back and saves the confirmed visit to local SQLite. Cloud follow-up requests contain the current utterance, the kind of question, and visit-local field paths and entry types. Worker and visit IDs, earlier utterances, existing field values, signing tokens, audio and database contents stay local.

Google lists hosted `gemma-4-26b-a4b-it` and `gemma-4-31b-it`. The selected mixture-of-experts variant has a documented 256K-token context and system-instruction support. The gateway uses one `user` message, `systemInstruction`, temperature zero and `thinkingLevel: minimal`. Output is capped at 2,048 tokens for an initial report and 640 for a follow-up. Ollama options such as `keep_alive` and `format` apply only to the native provider. Google's structured-output support list omits Gemma. The initial prompt includes a sample entry with typed values, evidence and confidence. The gateway rejects malformed output, unexpected fields, out-of-range confidence and invalid turn paths. Local evidence and confirmation checks still apply. [Gemma on the Gemini API](https://gemma.ai/deployment/gemini-api/) · [Gemma 4 model card](https://gemma.ai/models/gemma-4/model-card/) · [REST generation](https://aistudio.google.com/api-reference/generate-content) · [Structured output support](https://aistudio.google.com/docs/structured-output)

Google currently lists Gemma 4 input and output as free. Check active project limits and region eligibility in AI Studio before enabling the public link. Google's unpaid terms permit use of inputs and outputs for product improvement and possible human review. Public tests must use fictional data and be limited to the permitted audience and regions. Google restricts clinical practice and medical advice, and requires paid services for API clients made available to users in the EEA, Switzerland or the United Kingdom. [Pricing](https://aistudio.google.com/docs/pricing#gemma-4) · [Rate limits](https://aistudio.google.com/docs/rate-limits) · [Gemini API terms](https://aistudio.google.com/docs/terms)

## Manual Render configuration

Create a separate **Web Service** from `main` in `ayushss5/INFEREX_ASHA`. For a Blueprint setup, use [render-gateway.yaml](../render-gateway.yaml) as the Blueprint path. The existing `render.yaml` defines the application stack.

| Render field | Setting |
| --- | --- |
| Name | `bolo-asha-gemma-gateway` |
| Language / runtime | Docker, with Python 3.12 in the image |
| Instance type | Free, one instance, 0.1 CPU and 512 MB RAM |
| Region | Oregon if matching the Blueprint, which uses Render's default |
| Root Directory | Leave blank to use the repository root (`.`) |
| Docker Build Context | `.` |
| Dockerfile Path | `./gateway/Dockerfile` |
| Build Command | Render builds from the Dockerfile. Leave any custom command unset. |
| Docker Command | Leave blank to use the Dockerfile's `CMD`. |
| Health Check Path | `/health` |
| Auto-Deploy | Off |
| Persistent disk and databases | None. Visits and signing keys live in the app's local storage. |
| Required secret | `GOOGLE_API_KEY` in the gateway's Render **Environment** panel. The Blueprint declares `sync: false`. |
| Port | Render supplies `PORT` with default `10000`. The container listens on `0.0.0.0` and uses `10000` if `PORT` is unset. |

Render terminates HTTPS at its edge. The Dockerfile runs one Uvicorn worker as UID/GID `65532`. The build installs `gateway/requirements.txt`. Use the following local equivalent from the repository root to rebuild the same Linux AMD64 image. [Render Docker](https://render.com/docs/docker) · [Blueprint reference](https://render.com/docs/blueprint-spec) · [Render port binding](https://render.com/docs/web-services#port-binding)

```bash
docker build --platform linux/amd64 -f gateway/Dockerfile -t bolo-asha-gemma-gateway .
```

The image invokes the following through `sh -c`.

```bash
exec uvicorn app.gemma_gateway:create_app --factory --host 0.0.0.0 --port "${PORT:-10000}" \
  --workers 1 --limit-concurrency 32 --no-proxy-headers --no-access-log
```

Keep the Google key in the gateway's Render environment or its private local equivalent. The build and judge app require no Google credential. Compose defaults to `https://bolo-asha-gemma-gateway.onrender.com`. `CLOUD_GEMMA_GATEWAY_URL` accepts an HTTPS origin override, and an explicit empty value disables the default.

## Checks after manual deployment

1. Open `GET /health` at the assigned `onrender.com` origin. Expect HTTP 200, service `bolo-gemma-gateway`, model `gemma-4-26b-a4b-it` and `configured: true`. This verifies process health and key presence. A schema-valid `POST /v1/extract` response verifies upstream access. Allow a cold Free instance to wake before measuring inference.
2. Send one fictional request through the deployed origin. The response should identify the model and return a draft with village `Rampur` and household count `6`. The gateway supplies its own Google credential.

   ```bash
   BOLO_GATEWAY_ORIGIN=https://YOUR-SERVICE.onrender.com
   curl --fail-with-body --max-time 30 "${BOLO_GATEWAY_ORIGIN}/v1/extract" \
     -H 'Content-Type: application/json' \
     --data '{"fictional":true,"language":"en","transcript":"I visited 6 houses in Rampur."}'
   ```

3. Run the judge app using the default Compose configuration. Compare each English, Bengali and Hindi extraction with its fictional report, and check clarification, correction, signed confirmation and one persistent save. Check `provider.extraction` for `cloud-gemma:gemma-4-26b-a4b-it` to confirm each successful hosted step. Record any HTTP 503, fallback, and recovery after cooldown.
4. Retest from a clean clone of the published judge revision. The [submission verification report](HACKATHON_SUBMISSION_VERIFICATION.md) records the tested source and outstanding release checks.

The deployed audit verified Render's outbound Google connection and complete hosted English, Bengali, and Hindi visits. It also observed intermittent upstream HTTP 503, a rejected Hindi draft, and automatic recovery on a later eligible request. The deployed health measurement was warm. Free services sleep after 15 minutes idle, can take about a minute to wake, and share 750 free instance hours per workspace per month. [Render Free](https://render.com/docs/free) · [Render compute plans](https://render.com/docs/compute-plans)

## Request limits and recovery

`POST /v1/extract` accepts JSON with an explicit fictional-data acknowledgement, one transcript of up to 2,400 characters (16 KiB total body), and optional bounded turn context. Bodies, actions, and outputs have fixed schemas. Callers supply no API destination, model, prompt template or generation parameters. Only the configured gateway origin receives judge transcripts and TLS certificate and hostname verification stay enabled. Messages and secrets are omitted from gateway logs and upstream errors are reduced to fixed messages. The normal app logs inference identifiers, statuses, durations and field counts.

One gateway process allows two concurrent upstream requests, eight upstream calls per rolling minute and 160 per rolling day. An upstream call has a 20-second deadline, and the app allows 24 seconds for the gateway. The app displays the main screen without waiting for the health probe. An initial capability check can wake a sleeping service. Repeated application status checks read local state. Each eligible visit step makes at most one upstream attempt per layer. A timed-out, misconfigured, malformed or throttled response can fall back to rules. The service honors HTTP `Retry-After` where supplied, with a maximum accepted delay of one day. A later eligible visit step can retry once the cooldown ends.

Google rate limits are shared at the project level and can include requests per minute, input tokens per minute and requests per day. Check the active values in AI Studio. HTTP 429 indicates throttling. The gateway also returns 429 when its own budget is reached. Google returned HTTP 503 with a high-demand message during the credentialed audit. [Gemini API rate limits](https://aistudio.google.com/docs/rate-limits)

The public gateway is anonymous. A caller can assert fictional consent and consume the shared budget. The gateway cannot verify whether free text is fictional. The in-memory budgets reset with the worker process and rate-limit across that single worker only. CORS does not authenticate callers. Keep the service out of clinical workflows, keep the Google project quota small and monitor it in AI Studio.

## Judge and independent Windows verification

After the judge revision is published, start Docker Desktop with Linux containers. In PowerShell run:

```powershell
git clone https://github.com/ayushss5/INFEREX_ASHA.git
cd INFEREX_ASHA
docker compose up --build
```

Open `http://localhost:8080` in a standalone browser. Use the browser's microphone permission and review the transcript before submitting it. Cloud extraction has a separate fictional-data checkbox. Check the provider shown in the visit, complete the signed read-back and confirm, reopen the visit in My Visits, and check the supervisor CSV. Restart with `docker compose restart app` to verify the same record is still there. Test Bengali, Hindi and English. For fallback, disconnect external network access after the images are built and keep the localhost app open. Verify a new typed visit still reaches a saved record. `docker compose down` stops the app and retains its records.

Physical microphone testing on an independent Windows laptop and deployed cloud verification remain pending. Local Chromium speech simulations exercise the browser integration. Linux AMD64 containers running through emulation on an Apple-silicon Mac establish image compatibility only.

## Rollback

The baseline is `424415e`. Compose uses rules when the gateway origin is explicitly empty. To disable cloud immediately, set `EXTRACTION_PROVIDER=rules` for the Compose process and recreate the app with `docker compose up -d`. To restore the baseline integration, reverse the reviewed cloud patch and rebuild. Keep the existing `bolo-data` volume. The change has no database migration and uses the same signing key and record schema. Native `scripts/run-app.sh` continues to use Ollama by default.
