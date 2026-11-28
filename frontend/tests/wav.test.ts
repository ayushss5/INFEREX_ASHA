import { describe, expect, test } from "vitest";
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

test("quiet speech with pauses reaches the same silence gate as the sidecar", () => {
  const recording = new Float32Array(16000 * 5);
  recording.set(sine(0.3, 0.008), 16000);
  expect(isUsable(recording, 16000)).toEqual({ ok: true });
});

// Resampling quality: at 44.1 kHz (this Mac's Chrome) a box filter changed IndicConformer transcripts in 8 of 19
// test clips; a windowed-sinc resampler in 1 of 19. These pin the properties that matter.
const tone = (hz: number, rate: number, seconds = 1, amp = 0.5) =>
  Float32Array.from({ length: Math.round(rate * seconds) }, (_, i) => amp * Math.sin((2 * Math.PI * hz * i) / rate));
const rmsOf = (x: Float32Array, skip = 400) => {
  let s = 0;
  for (let i = skip; i < x.length - skip; i++) s += x[i] * x[i];
  return Math.sqrt(s / (x.length - 2 * skip));
};

describe("downsample quality", () => {
  for (const rate of [44100, 48000]) {
    test(`speech-band tones keep their level at ${rate} Hz`, () => {
      for (const hz of [300, 1000, 3000, 6000]) {
        const out = downsample(tone(hz, rate), rate, 16000);
        expect(rmsOf(out) / (0.5 / Math.SQRT2)).toBeGreaterThan(0.94);
        expect(rmsOf(out) / (0.5 / Math.SQRT2)).toBeLessThan(1.06);
      }
    });
    test(`tones above 8 kHz do not fold back into the speech band at ${rate} Hz`, () => {
      for (const hz of [9000, 12000, 15000]) {
        expect(rmsOf(downsample(tone(hz, rate), rate, 16000))).toBeLessThan(0.02 * (0.5 / Math.SQRT2));
      }
    });
  }
  test("timing does not drift at a non-integer ratio", () => {
    const rate = 44100;
    const x = new Float32Array(rate * 2);
    x[Math.round(rate * 1.5)] = 1;                                   // a click 1.5 s in
    const out = downsample(x, rate, 16000);
    let at = 0;
    out.forEach((v, i) => { if (Math.abs(v) > Math.abs(out[at])) at = i; });
    expect(Math.abs(at - 16000 * 1.5)).toBeLessThanOrEqual(1);
    expect(Math.abs(out.length - 32000)).toBeLessThanOrEqual(1);
  });
});

test("fast enough for a phone: 30 s of 44.1 kHz audio in well under a second here", () => {
  const x = tone(440, 44100, 30);
  const started = performance.now();
  downsample(x, 44100, 16000);
  expect(performance.now() - started).toBeLessThan(800);
});

test("a rate with no short repeat (e.g. 22 050.5 Hz) still resamples correctly", () => {
  const out = downsample(tone(1000, 22050.5), 22050.5, 16000);
  expect(rmsOf(out) / (0.5 / Math.SQRT2)).toBeGreaterThan(0.94);
});
