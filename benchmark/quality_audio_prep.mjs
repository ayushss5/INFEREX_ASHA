// Browser PCM functions exercised in Node with a deterministic signal at common capture rates.
import { createHash } from "node:crypto";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
import { performance } from "node:perf_hooks";

const source = process.argv[2] ?? "frontend/src/lib/audio/wav.ts";
const { downsample, encodeWav, isUsable } = await import(pathToFileURL(resolve(source)).href);

const result = [];
for (const rate of [44100, 48000]) {
  for (const seconds of [1, 6, 30]) {
    const samples = Float32Array.from({ length: rate * seconds }, (_, i) =>
      Math.sin(2 * Math.PI * 690 * i / rate) * 0.06 + Math.sin(2 * Math.PI * 9500 * i / rate) * 0.035
    );
    const capture = () => {
      const started = performance.now();
      const pcm = downsample(samples, rate);
      if (isUsable(pcm, 16000).ok === false) throw new Error("Synthetic signal was unexpectedly rejected");
      return { elapsed: performance.now() - started, blob: encodeWav(pcm) };
    };
    const cold = capture();
    const warm = [];
    for (let iteration = 0; iteration < 21; iteration++) {
      const started = performance.now();
      capture();
      warm.push(performance.now() - started);
    }
    warm.sort((a, b) => a - b);
    result.push({
      rate, seconds, runs: warm.length, first_downsample_ms: Math.round(cold.elapsed * 100) / 100,
      warm_total_p50_ms: Math.round(warm[10] * 100) / 100,
      warm_total_p95_ms: Math.round(warm[19] * 100) / 100,
      wav_sha256: createHash("sha256").update(Buffer.from(await cold.blob.arrayBuffer())).digest("hex"),
    });
  }
}
console.log(JSON.stringify({ runtime: process.version, result }, null, 2));
