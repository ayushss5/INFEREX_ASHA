import { useEffect, useId, useRef, useState } from "react";
import { classifyMicError, micAllowedByPolicy } from "../lib/audio/mic";
import { uiCopy } from "../shared/copy";
import { Button } from "../components/ui";

export const speechLocales: Record<string, string | undefined> = { bn: "bn-IN", hi: "hi-IN", en: "en-IN" };
type SpeechError = "browser_speech_denied" | "browser_speech_failed" | "browser_speech_locale"
  | "browser_speech_network" | "browser_speech_silent" | "browser_speech_audio" | "browser_speech_service";

type RecognitionResults = ArrayLike<{ isFinal: boolean; 0?: { transcript: string } }>;
type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives?: number;
  onstart: (() => void) | null;
  onend: (() => void) | null;
  onerror: ((event: { error: string; message?: string }) => void) | null;
  onresult: ((event: { results: RecognitionResults; resultIndex?: number }) => void) | null;
  onaudiostart?: (() => void) | null;
  onsoundstart?: (() => void) | null;
  onspeechstart?: (() => void) | null;
  onspeechend?: (() => void) | null;
  onaudioend?: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
};

type BrowserWithSpeech = Window & {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};

export function browserRecognitionFor(lang: string) {
  if (typeof window === "undefined") return null;
  const browser = window as BrowserWithSpeech;
  const Recognizer = browser.SpeechRecognition ?? browser.webkitSpeechRecognition;
  const locale = speechLocales[lang];
  return typeof Recognizer === "function" && locale && browser.isSecureContext && micAllowedByPolicy()
    ? { Recognizer, locale } : null;
}

// Timings (ms). Recognition runs in continuous mode with interim results and ends when she pauses or taps Stop:
// - Safari (WebKit, WebSpeechRecognizerTask.mm) sends a final result only after the page calls stop(), and in
//   non-continuous mode it drops that final when Apple's task has already completed; abort() never delivers one.
// - Chrome sends a final result per utterance and keeps listening in continuous mode.
// So the words heard so far are always kept, and the attempt ends with a graceful stop(), never by discarding them.
const START_LIMIT = 15_000;      // the browser never started listening
const FIRST_WORDS_LIMIT = 12_000; // listening, but no words at all
const PAUSE_AFTER_FINAL = 1_500;  // she paused after a finished phrase
const PAUSE_AFTER_PARTIAL = 2_500; // she paused mid-phrase (no final yet)
const LONGEST = 45_000;           // one reply
const WAIT_WITH_WORDS = 3_000;    // after stop(): wait for the final result before using what was heard
const WAIT_WITHOUT_WORDS = 6_000; // after stop(): a late final result may still arrive
const GRACE_AFTER_END = 1_200;    // after end with nothing heard: some engines deliver the result late

type Attempt = {
  recognition: Recognition;
  text: string;
  started: number;
  log: string[];
  stopping: boolean;
  ended: boolean;
  finalAfterStop?: boolean;
  timer?: ReturnType<typeof setTimeout>;
  pause?: ReturnType<typeof setTimeout>;
  longest?: ReturnType<typeof setTimeout>;
};

const ERRORS: Record<string, SpeechError | undefined> = {
  "not-allowed": "browser_speech_denied", "service-not-allowed": "browser_speech_service",
  "language-not-supported": "browser_speech_locale", network: "browser_speech_network",
  "audio-capture": "browser_speech_audio", "no-speech": "browser_speech_silent",
};

/** What the recognizer heard so far: every result in the event (finals so far plus the current phrase). */
function heardText(results: RecognitionResults): { text: string; final: boolean } {
  const list = Array.from(results);
  const text = list.map((result) => result[0]?.transcript ?? "").join(" ").replace(/\s+/g, " ").trim();
  return { text, final: list.length > 0 && list.every((result) => result.isFinal) };
}

export function BrowserSpeech({ lang, onBegin, onTranscript, onFailure }: {
  lang: string;
  onBegin: () => void;
  onTranscript: (text: string) => void;
  onFailure?: () => void;
}) {
  const [phase, setPhase] = useState<"idle" | "starting" | "listening" | "finishing">("idle");
  const [error, setError] = useState<SpeechError | null>(null);
  const [heard, setHeard] = useState("");
  // Event sequence of the last unsuccessful attempt, for diagnosis: event names, timings and character counts only,
  // never the words (they may be health information).
  const [details, setDetails] = useState("");
  const active = useRef<Attempt | null>(null);
  const disclosureId = useId();

  function clearTimers(attempt: Attempt) {
    clearTimeout(attempt.timer);
    clearTimeout(attempt.pause);
    clearTimeout(attempt.longest);
  }

  /** Stop listening for events. The engine is cancelled only while it is still running and nothing more is expected
   * from it (a timeout, leaving the screen); after end or a final result following stop() it ends by itself. */
  function release(cancel = true) {
    const attempt = active.current;
    if (!attempt) return;
    active.current = null;
    clearTimers(attempt);
    const r = attempt.recognition;
    r.onstart = r.onend = r.onerror = r.onresult = null;
    r.onaudiostart = r.onsoundstart = r.onspeechstart = r.onspeechend = r.onaudioend = null;
    if (cancel && !attempt.ended) {
      try { r.abort(); } catch { /* the browser may have already ended recognition */ }
    }
  }

  useEffect(() => () => release(), []);

  function note(attempt: Attempt, event: string) {
    attempt.log.push(`${event} ${Math.round(performance.now() - attempt.started)}ms`);
  }

  function fail(reason: SpeechError) {
    const attempt = active.current;
    if (attempt) setDetails(attempt.log.join(" · "));
    release();
    setPhase("idle");
    setHeard("");
    setError(reason);
    onFailure?.();
  }

  /** End the attempt with what was heard, or as "nothing heard". */
  function finish(attempt: Attempt, otherwise: SpeechError = "browser_speech_silent") {
    if (active.current !== attempt) return;
    const text = attempt.text;
    if (!text) { fail(otherwise); return; }
    release(!attempt.finalAfterStop);
    setPhase("idle");
    setHeard("");
    setDetails("");
    onTranscript(text);
  }

  /** Ask the browser to finish gracefully: Safari delivers its final result only after this. */
  function stop() {
    const attempt = active.current;
    if (!attempt || attempt.stopping) return;
    attempt.stopping = true;
    clearTimers(attempt);
    note(attempt, "stop");
    setPhase("finishing");
    attempt.timer = setTimeout(() => finish(attempt), attempt.text ? WAIT_WITH_WORDS : WAIT_WITHOUT_WORDS);
    try { attempt.recognition.stop(); }
    catch { finish(attempt, "browser_speech_failed"); }
  }

  const available = browserRecognitionFor(lang);
  if (!available) return null;
  const { Recognizer, locale } = available;

  function start(RecognitionClass: new () => Recognition, speechLocale: string) {
    if (active.current) return;
    setError(null);
    setDetails("");
    setHeard("");
    let attempt: Attempt | null = null;
    try {
      const recognition = new RecognitionClass();
      const current: Attempt = { recognition, text: "", started: performance.now(), log: [], stopping: false,
        ended: false };
      attempt = current;
      active.current = current;
      current.timer = setTimeout(() => { note(current, "no-start"); fail("browser_speech_service"); }, START_LIMIT);
      recognition.lang = speechLocale;
      recognition.continuous = true;
      recognition.interimResults = true;
      try { recognition.maxAlternatives = 1; } catch { /* optional */ }
      const mine = () => active.current === current;
      recognition.onstart = () => {
        if (!mine()) return;
        note(current, "start");
        clearTimeout(current.timer);
        current.timer = setTimeout(() => { note(current, "no-words"); stop(); }, FIRST_WORDS_LIMIT);
        current.longest = setTimeout(() => { note(current, "longest"); stop(); }, LONGEST);
        setPhase("listening");
      };
      for (const name of ["audiostart", "soundstart", "speechstart", "speechend", "audioend"] as const) {
        recognition[`on${name}`] = () => { if (mine()) note(current, name); };
      }
      recognition.onresult = ({ results }) => {
        if (!mine()) return;
        const { text, final } = heardText(results);
        note(current, `result-${final ? "final" : "partial"}(${text.length})`);
        if (!text) return;
        current.text = text;
        setHeard(text);
        if (current.ended || current.stopping) {
          // after end nothing more comes; after stop() a final result is the last one: use it now
          if (final && current.stopping) current.finalAfterStop = true;
          if (current.ended || final) finish(current);
          return;
        }
        clearTimeout(current.timer);
        clearTimeout(current.pause);
        current.pause = setTimeout(() => { note(current, "pause"); stop(); }, final ? PAUSE_AFTER_FINAL : PAUSE_AFTER_PARTIAL);
      };
      recognition.onerror = ({ error: reason, message }) => {
        if (!mine()) return;
        note(current, `error:${reason}${message ? `(${message.slice(0, 60)})` : ""}`);
        // words already heard are kept; she reviews them before anything is sent
        if (current.text) { finish(current); return; }
        fail(ERRORS[reason] ?? "browser_speech_failed");
      };
      recognition.onend = () => {
        if (!mine()) return;
        note(current, "end");
        current.ended = true;
        clearTimers(current);
        if (current.text) { finish(current); return; }
        setPhase("finishing");
        current.timer = setTimeout(() => finish(current), GRACE_AFTER_END);
      };
      onBegin();
      setPhase("starting");
      recognition.start();
      note(current, "start-called");
    } catch (startError) {
      if (attempt) note(attempt, `throw:${(startError as Error)?.name ?? "error"}`);
      const reason = classifyMicError(startError);
      fail(reason === "denied" || reason === "policy" ? "browser_speech_denied"
        : reason === "no_device" || reason === "busy" ? "browser_speech_audio" : "browser_speech_failed");
    }
  }

  const listening = phase === "listening" || phase === "finishing";
  return (
    <div className="input-note browser-speech" data-testid="browser-speech" data-phase={phase}>
      <p id={disclosureId}>{uiCopy(lang, "browser_speech_disclosure")}</p>
      {listening ? (
        <Button type="button" variant="primary" onClick={stop} disabled={phase === "finishing"}
          data-testid="browser-speech-stop">
          {uiCopy(lang, phase === "finishing" ? "browser_speech_wait" : "browser_speech_stop")}
        </Button>
      ) : (
        <Button type="button" variant="secondary" aria-describedby={disclosureId} disabled={phase !== "idle"}
          onClick={() => start(Recognizer, locale)} data-testid="browser-speech-start">
          {uiCopy(lang, phase === "idle" ? "browser_speech_agree" : "browser_speech_wait")}
        </Button>
      )}
      {listening && (
        <p className="browser-speech-live" aria-live="polite" data-testid="browser-speech-live">
          {heard || uiCopy(lang, "browser_speech_listening")}
        </p>
      )}
      {error && <>
        <p role="alert">{uiCopy(lang, error)}</p>
        <p>{uiCopy(lang, "browser_speech_dictation")}</p>
        {details && (
          <details className="browser-speech-details">
            <summary>{uiCopy(lang, "browser_speech_details")}</summary>
            <code data-testid="browser-speech-details">{details}</code>
          </details>
        )}
      </>}
    </div>
  );
}
