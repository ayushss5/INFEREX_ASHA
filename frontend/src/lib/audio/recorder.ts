import { classifyMicError, micPrecheck, type MicProblem } from "./mic";
import { trackLevel } from "./level";
import { MAX_SECONDS, TARGET_RATE, downsample } from "./wav";

export class MicUnavailable extends Error {
  name = "MicUnavailable";
  constructor(public reason: MicProblem) {
    super(reason);
  }
}

export interface Recording {
  stop(): Promise<Float32Array>; // 16 kHz mono samples
}

/** Start capturing the real microphone. Every failure is a MicUnavailable with a reason the worker can act on;
 * nothing is left running after a failure (the stream and the audio context are released). */
export async function startRecording(onLevel: (level: number) => void, onAutoStop?: () => void): Promise<Recording> {
  const pre = micPrecheck();
  if (pre) throw new MicUnavailable(pre);
  let ctx: AudioContext;
  try {
    ctx = new AudioContext();
  } catch (e) {
    throw new MicUnavailable(classifyMicError(e));
  }
  // Start resuming while the tap still counts as user activation. Permission can take several seconds.
  const resumed = ctx.resume().then(() => true, () => false);
  let stream: MediaStream | undefined;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    if (ctx.audioWorklet && typeof AudioWorkletNode !== "undefined") {
      let deadline: ReturnType<typeof setTimeout> | undefined;
      try {
        const ready = await Promise.race([resumed, new Promise<false>((resolve) => {
          deadline = setTimeout(() => resolve(false), 2500);
        })]);
        if (!ready) throw new MicUnavailable("failed");
        await ctx.audioWorklet.addModule("/pcm-worklet.js");
        return capture(ctx, stream, onLevel, onAutoStop);
      } catch (error) {
        if (typeof MediaRecorder === "undefined") throw error;
      } finally {
        clearTimeout(deadline);
      }
    }
    // MediaRecorder reads the input stream directly, including on systems with no audio output device.
    return captureMedia(ctx, stream, onLevel, onAutoStop);
  } catch (e) {
    stream?.getTracks().forEach((t) => t.stop());
    void ctx.close().catch(() => {});
    throw e instanceof MicUnavailable ? e : new MicUnavailable(classifyMicError(e));
  }
}

/** Decode the browser's own recording format locally and keep the ASR wire format unchanged. */
function captureMedia(context: AudioContext, stream: MediaStream, onLevel: (level: number) => void,
  onAutoStop?: () => void): Recording {
  const recorder = new MediaRecorder(stream);
  const chunks: Blob[] = [];
  let failed = false;
  recorder.ondataavailable = ({ data }) => { if (data.size) chunks.push(data); };
  const recorded = new Promise<void>((resolve) => {
    recorder.onstop = () => resolve();
    recorder.onerror = () => { failed = true; resolve(); onAutoStop?.(); };
  });
  recorder.start();
  const source = context.createMediaStreamSource(stream);
  const stopLevel = trackLevel(context, source, onLevel);
  const timer = setTimeout(() => onAutoStop?.(), MAX_SECONDS * 1000);
  const track = stream.getAudioTracks()[0];
  const ended = () => onAutoStop?.();
  track?.addEventListener("ended", ended, { once: true });
  let stopped: Promise<Float32Array> | null = null;
  return {
    stop() {
      stopped ??= (async () => {
        clearTimeout(timer);
        stopLevel();
        source.disconnect();
        track?.removeEventListener("ended", ended);
        try {
          if (recorder.state !== "inactive") recorder.stop();
          let deadline: ReturnType<typeof setTimeout> | undefined;
          try {
            await Promise.race([recorded, new Promise<never>((_, reject) => {
              deadline = setTimeout(() => reject(new MicUnavailable("failed")), 3000);
            })]);
          } finally {
            clearTimeout(deadline);
            stream.getTracks().forEach((item) => item.stop());
          }
          if (failed) throw new MicUnavailable("failed");
          if (!chunks.length) return new Float32Array();
          const buffer = await context.decodeAudioData(await new Blob(chunks, { type: recorder.mimeType }).arrayBuffer())
            .catch(() => { throw new MicUnavailable("failed"); });
          return downsample(buffer.getChannelData(0), buffer.sampleRate, TARGET_RATE);
        } finally {
          stream.getTracks().forEach((item) => item.stop());
          await context.close().catch(() => {});
        }
      })();
      return stopped;
    },
  };
}

function capture(context: AudioContext, stream: MediaStream, onLevel: (level: number) => void, onAutoStop?: () => void): Recording {
  const source = context.createMediaStreamSource(stream);
  const tap = new AudioWorkletNode(context, "pcm-tap");
  const mute = context.createGain();
  mute.gain.value = 0;                                   // pulled by the destination in every browser, but silent
  const chunks: Float32Array[] = [];
  tap.port.onmessage = (e: MessageEvent<Float32Array>) => chunks.push(e.data);
  source.connect(tap);
  tap.connect(mute).connect(context.destination);
  const stopLevel = trackLevel(context, source, onLevel);
  const timer = setTimeout(() => onAutoStop?.(), MAX_SECONDS * 1000);
  const track = stream.getAudioTracks()[0];
  track?.addEventListener("ended", () => onAutoStop?.(), { once: true });   // unplugged, or taken by the system

  let stopped: Promise<Float32Array> | null = null;
  return {
    stop() {
      stopped ??= (async () => {
        clearTimeout(timer);
        stopLevel();
        source.disconnect();
        tap.disconnect();
        stream.getTracks().forEach((t) => t.stop());
        const rate = context.sampleRate;
        await context.close().catch(() => {});
        const all = new Float32Array(chunks.reduce((n, c) => n + c.length, 0));
        let o = 0;
        for (const c of chunks) { all.set(c, o); o += c.length; }
        return downsample(all, rate, TARGET_RATE);
      })();
      return stopped;
    },
  };
}
