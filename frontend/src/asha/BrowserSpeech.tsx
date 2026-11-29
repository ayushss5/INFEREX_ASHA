import { useEffect, useId, useRef, useState } from "react";
import { micAllowedByPolicy } from "../lib/audio/mic";
import { uiCopy } from "../shared/copy";
import { Button } from "../components/ui";

const locales: Record<string, string | undefined> = { bn: "bn-IN", hi: "hi-IN", en: "en-IN" };

type Recognition = {
  lang: string;
  onstart: (() => void) | null;
  onend: (() => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onresult: ((event: { results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
};

type BrowserWithSpeech = Window & {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};

export function browserRecognitionFor(lang: string) {
  const browser = window as BrowserWithSpeech;
  const Recognizer = browser.SpeechRecognition ?? browser.webkitSpeechRecognition;
  const locale = locales[lang];
  return Recognizer && locale && browser.isSecureContext && micAllowedByPolicy() ? { Recognizer, locale } : null;
}

export function BrowserSpeech({ lang, onBegin, onTranscript }: {
  lang: string;
  onBegin: () => void;
  onTranscript: (text: string) => void;
}) {
  const [phase, setPhase] = useState<"idle" | "starting" | "listening" | "finishing">("idle");
  const [error, setError] = useState<"browser_speech_denied" | "browser_speech_failed" | "browser_speech_locale" | null>(null);
  const active = useRef<{ recognition: Recognition; timer: ReturnType<typeof setTimeout> } | null>(null);
  const disclosureId = useId();

  function release() {
    const attempt = active.current;
    if (!attempt) return;
    active.current = null;
    clearTimeout(attempt.timer);
    const r = attempt.recognition;
    r.onstart = r.onend = r.onerror = r.onresult = null;
    try { r.abort(); } catch { /* the browser may have already ended recognition */ }
  }

  useEffect(() => release, []);

  const available = browserRecognitionFor(lang);
  if (!available) return null;
  const { Recognizer, locale } = available;

  function start(RecognitionClass: new () => Recognition, speechLocale: string) {
    if (active.current) return;
    setError(null);
    const fail = (reason: NonNullable<typeof error>) => {
      release();
      setPhase("idle");
      setError(reason);
    };
    try {
      const recognition = new RecognitionClass();
      recognition.lang = speechLocale;
      active.current = { recognition, timer: setTimeout(() => fail("browser_speech_failed"), 30_000) };
      recognition.onstart = () => setPhase("listening");
      recognition.onend = () => fail("browser_speech_failed");
      recognition.onerror = ({ error: reason }) => fail(
        reason === "not-allowed" || reason === "service-not-allowed" ? "browser_speech_denied"
        : reason === "language-not-supported" ? "browser_speech_locale" : "browser_speech_failed",
      );
      recognition.onresult = ({ results }) => {
        const text = Array.from(results).filter((result) => result.isFinal).map((result) => result[0].transcript.trim())
          .filter(Boolean).join(" ");
        if (!text) return;
        release();
        setPhase("idle");
        onTranscript(text);
      };
      onBegin();
      setPhase("starting");
      recognition.start();
    } catch {
      fail("browser_speech_failed");
    }
  }

  return (
    <div className="input-note">
      <p id={disclosureId}>{uiCopy(lang, "browser_speech_disclosure")}</p>
      {phase === "listening" ? (
        <Button type="button" variant="secondary" onClick={() => {
          setPhase("finishing");
          try { active.current?.recognition.stop(); }
          catch { release(); setPhase("idle"); setError("browser_speech_failed"); }
        }}>{uiCopy(lang, "browser_speech_stop")}</Button>
      ) : (
        <Button type="button" variant="secondary" aria-describedby={disclosureId} disabled={phase !== "idle"}
          onClick={() => start(Recognizer, locale)}>
          {uiCopy(lang, phase === "idle" ? "browser_speech_agree" : "browser_speech_wait")}
        </Button>
      )}
      {error && <p role="alert">{uiCopy(lang, error)}</p>}
    </div>
  );
}
