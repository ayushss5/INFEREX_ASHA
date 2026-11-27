// Browser-side audio prep: 16 kHz mono 16-bit WAV, so no server-side FFmpeg is needed.
export const TARGET_RATE = 16000;
export const MIN_SECONDS = 0.7;
export const MIN_RMS = 0.01;
export const MAX_SECONDS = 30;

export function rms(samples: Float32Array): number {
  if (!samples.length) return 0;
  let sum = 0;
  for (const s of samples) sum += s * s;
  return Math.sqrt(sum / samples.length);
}

export function downsample(input: Float32Array, fromRate: number, toRate = TARGET_RATE): Float32Array {
  if (fromRate === toRate) return input;
  const ratio = fromRate / toRate;
  const out = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let acc = 0;
    for (let j = start; j < end; j++) acc += input[j];
    out[i] = acc / Math.max(1, end - start); // box filter: averaging also low-passes before decimation
  }
  return out;
}

export function encodeWav(samples: Float32Array, sampleRate = TARGET_RATE): Blob {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const write = (o: number, s: string) => [...s].forEach((c, i) => view.setUint8(o + i, c.charCodeAt(0)));
  write(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  write(8, "WAVE");
  write(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  write(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true));
  return new Blob([buffer], { type: "audio/wav" });
}

export type Usable = { ok: true } | { ok: false; reason: "too_short" | "too_quiet" };

export function isUsable(samples: Float32Array, rate: number): Usable {
  if (samples.length / rate < MIN_SECONDS) return { ok: false, reason: "too_short" };
  if (rms(samples) < MIN_RMS) return { ok: false, reason: "too_quiet" };
  return { ok: true };
}
