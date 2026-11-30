# Cloud Gemma 4 deployment

## Application and model

The browser sends the reviewed transcript to the local application API. When the worker opts in for a fictional visit, the local API calls the Render gateway over HTTPS. The gateway creates the instruction and calls Google's `v1beta/models/gemma-4-26b-a4b-it:generateContent`. The local API checks evidence, resolves the conversation, signs the read-back and saves the confirmed visit to local SQLite. Cloud follow-up requests contain the current utterance, the kind of question, and visit-local field paths and entry types. Worker and visit IDs, earlier utterances, existing field values, signing tokens, audio and database contents stay local.

Google lists hosted `gemma-4-26b-a4b-it` and `gemma-4-31b-it`. The selected mixture-of-experts variant has a documented 256K-token context and system-instruction support. The gateway uses one `user` message, `systemInstruction`, temperature zero and `thinkingLevel: minimal`. Output is capped at 2,048 tokens for an initial report and 640 for a follow-up. Ollama options such as `keep_alive` and `format` apply only to the native provider. Google's structured-output support list omits Gemma. The initial prompt includes a sample entry with typed values, evidence and confidence. The gateway rejects malformed output, unexpected fields, out-of-range confidence and invalid turn paths. Local evidence and confirmation checks still apply. [Gemma on the Gemini API](https://gemma.ai/deployment/gemini-api/) · [Gemma 4 model card](https://gemma.ai/models/gemma-4/model-card/) · [REST generation](https://aistudio.google.com/api-reference/generate-content) · [Structured output support](https://aistudio.google.com/docs/structured-output)

Google currently lists Gemma 4 input and output as free. Check active project limits and region eligibility in AI Studio before enabling the public link. Google's unpaid terms permit use of inputs and outputs for product improvement and possible human review. Public tests must use fictional data and be limited to the permitted audience and regions. Google restricts clinical practice and medical advice, and requires paid services for API clients made available to users in the EEA, Switzerland or the United Kingdom. [Pricing](https://aistudio.google.com/docs/pricing#gemma-4) · [Rate limits](https://aistudio.google.com/docs/rate-limits) · [Gemini API terms](https://aistudio.google.com/docs/terms)

## Render setup after approval

1. Publish the approved revision to a branch Render can read. Create a separate Render Blueprint with path `render-gateway.yaml`, or a Free Docker Web Service from that branch. For manual setup use the repository root for the build context, `gateway/Dockerfile` as the Dockerfile, `/health` as the health path, and turn auto-deploy off. Keep the existing application Blueprint in `render.yaml`.
2. In the gateway's private **Environment** panel, set `GOOGLE_API_KEY` to the key for the approved Gemini API project. Keep the key in approved private server environments. The gateway reads it at process startup. The app, frontend bundle, Compose and Git require no Google credential.
3. Approve deployment of the Free gateway and record the assigned `https://…onrender.com` origin. The image runs one non-root Python 3.12 Uvicorn worker on `0.0.0.0:$PORT`. It uses FastAPI and HTTPX, with zero local model weights, database connections or disks. Render's Free service has 0.1 CPU and 512 MB RAM. It can sleep after 15 minutes of inactivity and may take about a minute to wake. [Render Free](https://render.com/docs/free) · [Render compute plans](https://render.com/docs/compute-plans)
4. From an approved private QA runner, verify a direct `generateContent` request with the fixed model and the key in the `x-goog-api-key` header. Use fictional input and collect only model ID, HTTP status and latency. Check the deployed `/health`, then the fixed `POST /v1/extract` endpoint. A health response verifies the gateway process only. `configured` indicates the key is present. A successful extraction with valid JSON is a separate check.
5. Temporarily point the judge app at the verified HTTPS origin with `CLOUD_GEMMA_GATEWAY_URL`. Test a new fictional worker and visit in Hindi, Bengali and English. Include edited speech transcripts, count and age corrections, duration in months, identity ambiguity, negated referral, explicit confirmation, CSV and restart persistence. Confirm the actual `provider.extraction` is `cloud-gemma:gemma-4-26b-a4b-it` for successful model steps, and compare the confirmed fields with each report. Record times, schema failures, fallback and recovery without publishing patient text or credentials.
6. After the deployed gateway passes those checks, set the verified origin as the public default in `docker-compose.yml`. Obtain approval for that change and repeat the test from an anonymous fresh clone, with its clean environment and standard Compose command.

## Request limits and recovery

`POST /v1/extract` accepts JSON with an explicit fictional-data acknowledgement, one transcript of up to 2,400 characters (16 KiB total body), and optional bounded turn context. Bodies, actions, and outputs have fixed schemas. Callers supply no API destination, model, prompt template or generation parameters. Only the configured gateway origin receives judge transcripts and TLS certificate and hostname verification stay enabled. Messages and secrets are omitted from gateway logs and upstream errors are reduced to fixed messages. The normal app logs inference identifiers, statuses, durations and field counts.

One gateway process allows two concurrent upstream requests, eight upstream calls per rolling minute and 160 per rolling day. An upstream call has a 20-second deadline, and the app allows 24 seconds for the gateway. The app displays the main screen without waiting for the health probe. An initial capability check can wake a sleeping service. Repeated application status checks read local state. Each eligible visit step makes at most one upstream attempt per layer. A timed-out, misconfigured, malformed or throttled response can fall back to rules. The service honors HTTP `Retry-After` where supplied, with a maximum accepted delay of one day. A later eligible visit step can retry once the cooldown ends.

Google rate limits are shared at the project level and can include requests per minute, input tokens per minute and requests per day. Check the active values in AI Studio. HTTP 429 indicates throttling. The gateway also returns 429 when its own budget is reached. Google returned HTTP 503 with a high-demand message during the credentialed audit. [Gemini API rate limits](https://aistudio.google.com/docs/rate-limits)

The public gateway is anonymous. A caller can assert fictional consent and consume the shared budget. The gateway cannot verify whether free text is fictional. The in-memory budgets reset with the worker process and rate-limit across that single worker only. CORS does not authenticate callers. Keep the service out of clinical workflows, keep the Google project quota small and monitor it in AI Studio.

## Judge and independent Windows verification

After the approved revision and verified default URL are public, start Docker Desktop with Linux containers. In PowerShell run:

```powershell
git clone https://github.com/ayushss5/INFEREX_ASHA.git
cd INFEREX_ASHA
docker compose up --build
```

Open `http://localhost:8080` in a standalone browser. Use the browser's microphone permission and review the transcript before submitting it. Cloud extraction has a separate fictional-data checkbox. Check the provider shown in the visit, complete the signed read-back and confirm, reopen the visit in My Visits, and check the supervisor CSV. Restart with `docker compose restart app` to verify the same record is still there. Test Bengali, Hindi and English. For fallback, disconnect external network access after the images are built and keep the localhost app open. Verify a new typed visit still reaches a saved record. `docker compose down` stops the app and retains its records.

Physical microphone testing on an independent Windows laptop and deployed cloud verification remain pending. Local Chromium speech simulations exercise the browser integration. Linux AMD64 containers running through emulation on an Apple-silicon Mac establish image compatibility only.

## Rollback

The baseline is `424415e`. Compose starts with rules when the gateway origin is empty. To disable cloud immediately, set `EXTRACTION_PROVIDER=rules` for the Compose process and recreate the app with `docker compose up -d`. To restore the baseline integration, reverse the reviewed cloud patch and rebuild. Keep the existing `bolo-data` volume. The change has no database migration and uses the same signing key and record schema. Native `scripts/run-app.sh` continues to use Ollama by default.
