import { expect, test } from "vitest";
import { downsample, encodeWav, isUsable, rms } from "../src/lib/audio/wav";

const sine = (seconds: number, amp: number, rate = 16000) =>
  Float32Array.from({ length: Math.round(seconds * rate) }, (_, i) => amp * Math.sin((2 * Math.PI * 440 * i) / rate));

test("WAV header is 16 kHz mono 16-bit PCM", async () => {
  const blob = encodeWav(sine(0.1, 0.5), 16000);
  const view = new DataView(await blob.arrayBuffer());
  const str = (o: number) => String.fromCharCode(...[0, 1, 2, 3].map((i) => view.getUint8(o + i)));
  expect(str(0)).toBe("RIFF");
  expect(str(8)).toBe("WAVE");
  expect(view.getUint16(20, true)).toBe(1); // PCM
  expect(view.getUint16(22, true)).toBe(1); // mono
  expect(view.getUint32(24, true)).toBe(16000);
  expect(view.getUint16(34, true)).toBe(16);
  expect(blob.size).toBe(44 + 1600 * 2);
  expect(blob.type).toBe("audio/wav");
});

test("downsample 48k to 16k keeps one third of the samples", () => {
  expect(downsample(sine(1, 0.5, 48000), 48000, 16000).length).toBe(16000);
});

test("rms of a full-scale sine is ~0.707", () => {
  expect(rms(sine(1, 1))).toBeCloseTo(Math.SQRT1_2, 2);
});

test("silence detection (Review Focus 2)", () => {
  expect(isUsable(sine(0.5, 0.2), 16000)).toEqual({ ok: false, reason: "too_short" });
  expect(isUsable(sine(2, 0.001), 16000)).toEqual({ ok: false, reason: "too_quiet" });
  expect(isUsable(sine(2, 0.2), 16000)).toEqual({ ok: true });
});
