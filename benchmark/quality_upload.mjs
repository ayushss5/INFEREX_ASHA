// Measure Chromium's request-send interval independently of model work on local, silent WAVs.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { resolve } from "node:path";

const require = createRequire(resolve("frontend/package.json"));
const { chromium } = require("playwright");
const base = process.env.BOLO_QUALITY_BASE ?? "http://127.0.0.1:8080";
const browser = await chromium.launch();
try {
  const context = await browser.newContext({ serviceWorkers: "block" });
  const page = await context.newPage();
  await page.goto(base);
  const network = await context.newCDPSession(page);
  await network.send("Network.enable");
  const stages = [];
  for (const seconds of [1, 6, 30]) {
    const sends = [];
    for (let trial = 0; trial < 21; trial++) {
      const response = new Promise((resolveTiming) => {
        const record = ({ response: reply }) => {
          if (reply.url !== base + "/api/transcribe") return;
          network.off("Network.responseReceived", record);
          resolveTiming(reply.timing);
        };
        network.on("Network.responseReceived", record);
      });
      const status = await page.evaluate(async (duration) => {
        const size = duration * 16000 * 2;
        const bytes = new Uint8Array(44 + size);
        const view = new DataView(bytes.buffer);
        const tag = (at, text) => bytes.set(new TextEncoder().encode(text), at);
        tag(0, "RIFF"); view.setUint32(4, 36 + size, true);
        tag(8, "WAVE"); tag(12, "fmt "); view.setUint32(16, 16, true);
        view.setUint16(20, 1, true); view.setUint16(22, 1, true);
        view.setUint32(24, 16000, true); view.setUint32(28, 32000, true);
        view.setUint16(32, 2, true); view.setUint16(34, 16, true);
        tag(36, "data"); view.setUint32(40, size, true);
        const form = new FormData();
        form.append("lang", "en");
        form.append("audio", new Blob([bytes], { type: "audio/wav" }), "silence.wav");
        return (await fetch("/api/transcribe", { method: "POST", body: form })).status;
      }, seconds);
      assert.equal(status, 422);
      const { sendStart, sendEnd } = await response;
      sends.push(Math.round((sendEnd - sendStart) * 1000) / 1000);
    }
    sends.sort((a, b) => a - b);
    stages.push({ seconds, wav_bytes: 44 + 32000 * seconds, runs: sends.length, p50_ms: sends[10], p95_ms: sends[19] });
  }
  console.log(JSON.stringify({ transport: "Chromium CDP sendEnd minus sendStart (loopback)", stages }, null, 2));
} finally {
  await browser.close();
}
