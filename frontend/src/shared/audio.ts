// Spoken questions and read-backs. Speech is a convenience, never a dependency: a failure leaves the text on screen,
// it never changes the visit and never counts as an answer.
//
// One audio element for the whole app, so two things are never spoken at once; every request gets a generation
// number, so audio for a question that is no longer current can never start playing.
export type SpeechState = "idle" | "loading" | "playing" | "failed";

// 0.05 s of silence: played on the worker's first tap so browsers that require a gesture (Safari) allow later speech
const SILENCE = "data:audio/wav;base64,UklGRkQDAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YSADAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==";

class SpeechPlayer {
  private el: HTMLAudioElement | null = null;
  private generation = 0;
  private pending: (() => void) | null = null;   // settles the request being replaced
  private listeners = new Set<(s: SpeechState) => void>();
  state: SpeechState = "idle";
  url: string | null = null;

  private audio(): HTMLAudioElement | null {
    if (typeof Audio === "undefined") return null;
    this.el ??= new Audio();
    return this.el;
  }

  private set(state: SpeechState) {
    this.state = state;
    this.listeners.forEach((fn) => fn(state));
  }

  subscribe(fn: (s: SpeechState) => void): () => void {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }

  /** Call inside a click/tap handler: lets the browser play later speech that starts after a network wait. */
  unlock() {
    const el = this.audio();
    if (!el || this.state === "playing" || this.state === "loading") return;
    el.muted = true;
    el.src = SILENCE;
    Promise.resolve(el.play()).catch(() => {}).finally(() => { el.muted = false; });
  }

  /** Speak this URL now, cutting off anything still playing. Resolves when it ends, fails or is replaced. */
  play(url: string | null | undefined, onElement?: (el: HTMLAudioElement) => void): Promise<void> {
    const el = this.audio();
    this.stop();
    if (!url || !el) return Promise.resolve();
    const mine = ++this.generation;
    this.url = url;
    el.muted = false;
    el.src = url;
    onElement?.(el);
    this.set("loading");
    return new Promise((resolve) => {
      const current = () => mine === this.generation;
      const detach = () => {
        el.removeEventListener("playing", onPlaying);
        el.removeEventListener("ended", onEnded);
        el.removeEventListener("error", onError);
        if (current()) this.pending = null;
      };
      const finish = (state: SpeechState) => {
        detach();
        if (current()) this.set(state);
        resolve();
      };
      const onPlaying = () => { if (current()) this.set("playing"); };
      const onEnded = () => finish("idle");
      const onError = () => finish("failed");
      this.pending = () => { detach(); resolve(); };      // replaced or stopped: done, and deaf to the old load
      el.addEventListener("playing", onPlaying);
      el.addEventListener("ended", onEnded);
      el.addEventListener("error", onError);
      Promise.resolve(el.play()).catch((e: unknown) => {
        // NotAllowedError: the browser wants a tap first; the worker can press "listen again". Not a failure of speech.
        if (!current()) return;
        finish(e instanceof DOMException && e.name === "NotAllowedError" ? "idle" : "failed");
      });
    });
  }

  replay(): Promise<void> {
    return this.play(this.url);
  }

  stop() {
    const pending = this.pending;
    this.pending = null;
    this.generation++;
    pending?.();
    if (this.el) {
      this.el.pause();
      this.el.removeAttribute("src");
      this.el.load();
    }
    if (this.state !== "idle") this.set("idle");
  }

  /** Forget the current question entirely (a new visit, a saved visit). */
  clear() {
    this.stop();
    this.url = null;
  }
}

export const speech = new SpeechPlayer();

/** Play a demo clip or a question through the shared player (never on top of other speech). */
export function playUrl(url: string | null | undefined, onElement?: (el: HTMLAudioElement) => void): Promise<void> {
  return speech.play(url, onElement);
}

export function stopAudio() {
  speech.stop();
}
