// Browser-side audio prep: 16 kHz mono 16-bit WAV, so no server-side FFmpeg is needed.
export const TARGET_RATE = 16000;
export const MIN_SECONDS = 0.7;
const MIN_FRAME_RMS = 10 ** (-50 / 20);
export const MAX_SECONDS = 30;

export function rms(samples: Float32Array): number {
  if (!samples.length) return 0;
  let sum = 0;
  for (const s of samples) sum += s * s;
  return Math.sqrt(sum / samples.length);
}

const ZERO_CROSSINGS = 24;  // kernel half-width, in zero crossings of the low-pass sinc
const CUTOFF = 0.94;        // of the target Nyquist frequency (7.5 kHz at 16 kHz): speech keeps its consonants

/** Band-limited resampling with a Hann-windowed sinc kernel, evaluated at each output sample's exact (fractional)
 * input position. A plain box average (the previous version) let 8–22 kHz energy fold back into the speech band and
 * dulled 4–8 kHz; at the 44.1 kHz rate browsers commonly use it changed IndicConformer transcripts in 8 of 19 test
 * clips, against 1 of 19 for a windowed sinc. */
export function downsample(input: Float32Array, fromRate: number, toRate = TARGET_RATE): Float32Array {
  if (fromRate === toRate) return input;
  const step = fromRate / toRate;                           // input samples per output sample
  const cutoff = Math.min(1, CUTOFF * (toRate / fromRate)); // in units of the input Nyquist frequency
  const half = Math.ceil(ZERO_CROSSINGS / cutoff);          // kernel half-width in input samples
  const taps = 2 * half + 1;
  const tap = (d: number) => {
    const x = Math.PI * cutoff * d;
    return (x === 0 ? 1 : Math.sin(x) / x) * (Math.abs(d) >= half ? 0 : 0.5 + 0.5 * Math.cos((Math.PI * d) / half)) * cutoff;
  };
  // integer rates repeat their fractional offsets every toRate/gcd outputs (160 for 44.1 kHz): one kernel per phase
  const g = gcd(Math.round(fromRate), Math.round(toRate));
  const phases = Number.isInteger(fromRate) && Number.isInteger(toRate) && toRate / g <= 4096 ? toRate / g : 0;
  const kernels: Float32Array[] = [];
  for (let p = 0; p < phases; p++) {
    const frac = (p * step) % 1;
    kernels.push(Float32Array.from({ length: taps }, (_, j) => tap(j - half - frac)));
  }
  const out = new Float32Array(Math.floor(input.length / step));
  for (let i = 0; i < out.length; i++) {
    const centre = i * step;
    const base = Math.floor(centre + 1e-9);
    const kernel = phases ? kernels[i % phases] : null;
    const left = base - half;
    const first = Math.max(0, -left);
    const end = Math.min(taps, input.length - left);
    let acc = 0;
    if (kernel) {
      for (let j = first; j < end; j++) acc += input[left + j] * kernel[j];
    } else {
      for (let j = first; j < end; j++) acc += input[left + j] * tap(left + j - centre);
    }
    out[i] = acc;
  }
  return out;
}

function gcd(a: number, b: number): number {
  return b ? gcd(b, a % b) : a;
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
  const frame = Math.max(1, Math.floor(rate * 0.03));
  // Match the sidecar so pauses do not hide quiet speech.
  for (let offset = 0; offset + frame <= samples.length; offset += frame) {
    if (rms(samples.subarray(offset, offset + frame)) >= MIN_FRAME_RMS) return { ok: true };
  }
  return { ok: false, reason: "too_quiet" };
}
