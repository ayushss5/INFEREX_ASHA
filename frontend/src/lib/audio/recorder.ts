import { trackLevel } from "./level";
import { MAX_SECONDS, TARGET_RATE, downsample } from "./wav";

export class MicUnavailable extends Error {
  name = "MicUnavailable";
  constructor(public reason: "denied" | "insecure" | "no_device") {
    super(reason);
  }
}

export interface Recording {
  stop(): Promise<Float32Array>; // 16 kHz mono samples
}

export async function startRecording(onLevel: (level: number) => void, onAutoStop?: () => void): Promise<Recording> {
  if (typeof window !== "undefined" && window.isSecureContext === false) throw new MicUnavailable("insecure");
  if (!navigator.mediaDevices?.getUserMedia) throw new MicUnavailable("no_device");
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
  } catch (e) {
    throw new MicUnavailable(e instanceof DOMException && e.name === "NotAllowedError" ? "denied" : "no_device");
  }
  const ctx = new AudioContext();
  await ctx.audioWorklet.addModule("/pcm-worklet.js");
  const source = ctx.createMediaStreamSource(stream);
  const tap = new AudioWorkletNode(ctx, "pcm-tap");
  const chunks: Float32Array[] = [];
  tap.port.onmessage = (e: MessageEvent<Float32Array>) => chunks.push(e.data);
  source.connect(tap);
  const stopLevel = trackLevel(ctx, source, onLevel);
  const timer = setTimeout(() => onAutoStop?.(), MAX_SECONDS * 1000);

  return {
    async stop() {
      clearTimeout(timer);
      stopLevel();
      source.disconnect();
      tap.disconnect();
      stream.getTracks().forEach((t) => t.stop());
      const rate = ctx.sampleRate;
      await ctx.close();
      const all = new Float32Array(chunks.reduce((n, c) => n + c.length, 0));
      let o = 0;
      for (const c of chunks) { all.set(c, o); o += c.length; }
      return downsample(all, rate, TARGET_RATE);
    },
  };
}
