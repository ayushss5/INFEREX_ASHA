// Speech playback is a nicety, never a dependency: every failure is swallowed and the text stays on screen.
let current: HTMLAudioElement | null = null;

export function playUrl(url: string | null | undefined, onElement?: (el: HTMLAudioElement) => void): Promise<void> {
  if (!url || typeof Audio === "undefined") return Promise.resolve();
  current?.pause();
  const el = new Audio(url);
  current = el;
  onElement?.(el);
  return new Promise((resolve) => {
    const done = () => resolve();
    el.addEventListener("ended", done, { once: true });
    el.addEventListener("error", done, { once: true });
    el.play().catch(done);
    setTimeout(done, 20_000);
  });
}

export function stopAudio() {
  current?.pause();
  current = null;
}
