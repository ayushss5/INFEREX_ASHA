// Real audio level (0..1) from an AnalyserNode — drives the Bolo ring, never a fake loop.
export function trackLevel(ctx: AudioContext, source: AudioNode, onLevel: (level: number) => void): () => void {
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 512;
  source.connect(analyser);
  const buf = new Float32Array(analyser.fftSize);
  let raf = 0;
  const tick = () => {
    analyser.getFloatTimeDomainData(buf);
    let sum = 0;
    for (const s of buf) sum += s * s;
    onLevel(Math.min(1, Math.sqrt(sum / buf.length) * 4));
    raf = requestAnimationFrame(tick);
  };
  tick();
  return () => { cancelAnimationFrame(raf); analyser.disconnect(); onLevel(0); };
}

let sharedCtx: AudioContext | null = null;

/** Level of a playing <audio> element (demo clips), so the ring reacts to the actual clip. */
export function trackElementLevel(el: HTMLAudioElement, onLevel: (level: number) => void): () => void {
  try {
    sharedCtx ??= new AudioContext();
    const src = sharedCtx.createMediaElementSource(el);
    src.connect(sharedCtx.destination);
    return trackLevel(sharedCtx, src, onLevel);
  } catch {
    return () => onLevel(0);
  }
}
