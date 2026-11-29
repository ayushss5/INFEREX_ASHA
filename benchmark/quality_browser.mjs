// Chromium microphone, live providers, and durable save against an isolated local application.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const require = createRequire(resolve("frontend/package.json"));
const { chromium } = require("playwright");
const fixtures = {
  hi: [ /हिन्दी/, "आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।",
    /घर|पीएचसी/, "सात साल", "नहीं, तेरह घर थे।", "हाँ, सही है" ],
  bn: [ /বাংলা/, "আজ সোনারপুরে বারোটা বাড়ি গেলাম। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, পি এইচ সি-তে পাঠিয়েছি।",
    /জ্বর|বারোটা/, "সাত বছর", "না, বাড়ি তেরোটা ছিল।", "হ্যাঁ, ঠিক আছে" ],
  en: [ /English/, "I visited twelve houses in Newtown. Rekha's daughter has had a cough for three days. I sent her to the PHC.",
    /houses|cough/i, "Seven years old", "No, I visited thirteen houses.", "Yes, that's correct." ],
};

const work = await mkdtemp(join(tmpdir(), "bolo-browser-quality-"));
const port = Number(process.env.BOLO_QUALITY_PORT || 8097);
const base = (p) => `http://127.0.0.1:${p}`;
const tts = process.env.BOLO_QUALITY_TTS || base(8766);
const out = process.env.BOLO_QUALITY_OUT;
let server;
const results = [];

async function start(p) {
  server = spawn(".venv/bin/python", ["-m", "uvicorn", "app.main:create_app", "--factory", "--port", String(p)], {
    cwd: "backend", stdio: ["ignore", "ignore", "inherit"], env: { ...process.env,
      DATABASE_URL: `sqlite:///${work}/visits.db`, STATIC_DIR: resolve("frontend/dist"), DEMO_SEED: "false",
      ASR_URL: base(8765), TTS_URL: tts, OLLAMA_BASE_URL: base(11434), GEMMA_MODEL: "gemma4:latest" },
  });
  for (let i = 0; i < 100; i++) {
    if (server.exitCode !== null) throw new Error("Isolated app exited");
    if (await fetch(base(p) + "/api/health").then((r) => r.ok, () => false)) return;
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error("Isolated app failed its readiness check");
}

async function stop() {
  if (!server || server.exitCode !== null) return;
  const exited = once(server, "exit");
  server.kill();
  await exited;
}

async function synthesize(lang, text) {
  const response = await fetch(tts + "/synthesize", { method: "POST",
    headers: { "content-type": "application/json" }, body: JSON.stringify({ lang, text }) });
  assert.equal(response.status, 200);
  const audio = Buffer.from(await response.arrayBuffer());
  assert.equal(audio.toString("ascii", 36, 40), "data");
  const bytesPerSecond = audio.readUInt32LE(28);
  const file = join(work, lang + ".wav");
  const padded = Buffer.concat([audio, Buffer.alloc(bytesPerSecond * 3)]);
  padded.writeUInt32LE(padded.length - 8, 4);
  padded.writeUInt32LE(padded.length - 44, 40);
  await writeFile(file, padded);
  return { file, ms: Math.ceil((audio.length - 44) * 1000 / bytesPerSecond) + 650 };
}

async function submit(page, route, button, text) {
  if (text) await page.getByTestId("type-input").fill(text);
  const pending = page.waitForResponse((r) => r.url().endsWith(route) && r.request().method() === "POST", { timeout: 60_000 });
  await page.getByTestId(button).click();
  const response = await pending;
  assert.equal(response.status(), 200, await response.text());
  return response.json();
}

async function visit(lang, [language, report, recognized, age, correction, yes]) {
  const { file, ms } = await synthesize(lang, report);
  const browser = await chromium.launch({ channel: "chromium", args: [
    "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${file}`,
  ] });
  try {
    const context = await browser.newContext({ serviceWorkers: "block" });
    await context.grantPermissions(["microphone"], { origin: base(port) });
    const page = await context.newPage();
    await page.goto(base(port));
    await page.getByRole("button", { name: language }).click();
    await page.getByTestId("setup-name").fill("Fictional browser " + lang);
    await page.getByTestId("setup-village").fill("Benchmark");
    await page.getByTestId("setup-continue").click();
    await page.getByTestId("start-visit").click();
    await page.locator('[data-testid="speech"][data-state="playing"]').waitFor({ timeout: 30_000 });
    await page.getByTestId("speech-stop").click();
    await page.getByTestId("speech-replay").click();
    const mic = page.getByTestId("mic");
    await mic.click();
    await page.locator('[data-testid="mic"][aria-pressed="true"]').waitFor();
    await page.waitForTimeout(ms);
    const upload = page.waitForResponse((r) => r.url().endsWith("/api/transcribe"));
    const started = performance.now();
    await mic.click();
    const response = await upload;
    assert.equal(response.status(), 200, await response.text());
    const speech = await response.json();
    const stopToTranscriptMs = Math.round(performance.now() - started);
    assert.match(speech.provider, lang === "en" ? /whisper/ : /indicconformer/);
    assert.match(speech.transcript, recognized);
    const textarea = page.getByTestId("heard-text");
    assert.equal(await textarea.inputValue(), speech.transcript);
    // Simulate an actual reviewer correcting any ASR wording before extraction.
    await textarea.fill(report);
    let body = await submit(page, "/api/visit/start", "heard-send");
    assert.equal(body.inference.engine, "gemma");
    assert.match(body.next.path, /\/age_years$/);
    body = await submit(page, "/api/visit/turn", "type-send", age);
    assert.equal(body.provider.extraction, "deterministic-age");
    assert.equal(body.next.kind, "readback");
    body = await submit(page, "/api/visit/turn", "type-send", correction);
    assert.equal(body.next.kind, "readback");
    assert.equal(body.visit.households_visited.value, 13);
    await page.locator('[data-testid="speech"][data-state="playing"]').waitFor({ timeout: 30_000 });
    const sample = await page.request.get(base(port) + body.next.audio_url, { headers: { Range: "bytes=0-43" } });
    assert.equal(sample.status(), 206);
    assert.equal((await sample.body()).toString("ascii", 0, 4), "RIFF");
    const save = page.waitForResponse((r) => r.request().method() === "PUT" && r.url().endsWith(body.visit.id)).catch(() => null);
    const final = await submit(page, "/api/visit/turn", "type-send", yes);
    assert.equal(final.next.kind, "ready_to_save");
    assert.equal((await save)?.status(), 200);
    await page.getByTestId("saved").waitFor();
    await page.locator(".saved-actions button").last().click();
    await page.getByTestId("my-visits").locator(`[data-visit-id="${final.visit.id}"]`).waitFor();
    await page.goto(base(port) + "/supervisor");
    await page.locator(`[data-worker="${final.visit.worker_id}"]`).click();
    const rows = page.getByTestId("visit-table").locator("tbody tr");
    await rows.first().waitFor();
    assert.equal(await rows.count(), 1);
    return { lang, stopToTranscriptMs, worker: final.visit.worker_id, visit: final.visit.id, passed: true,
      transcript: speech.transcript, provider: speech.provider, reviewedText: speech.transcript.trim() !== report };
  } finally {
    await browser.close();
  }
}

try {
  await start(port);
  for (const [lang, fixture] of Object.entries(fixtures)) {
    try {
      results.push(await visit(lang, fixture));
    } catch (error) {
      results.push({ lang, passed: false, error: String(error) });
    }
    console.log(JSON.stringify(results.at(-1)));
  }
  await stop();
  await start(port + 1);
  for (const row of results.filter((item) => item.passed)) {
    const saved = await fetch(base(port + 1) + `/api/visits?worker_id=${row.worker}`).then((r) => r.json());
    row.persisted = saved.length === 1 && saved[0].visit.id === row.visit && saved[0].visit.households_visited.value === 13;
  }
} finally {
  await stop();
  if (out) await writeFile(out, JSON.stringify(results, null, 2) + "\n");
}
process.exitCode = results.every((row) => row.passed && row.persisted) ? 0 : 1;
