import { useEffect, useRef, useState } from "react";
import { StopIcon, VolumeIcon } from "../components/Icons";
import { type SpeechState, speech } from "../shared/audio";
import { useI18n } from "../shared/i18n";
import { uiCopy } from "../shared/copy";

type LocalPlayback = { voice: SpeechSynthesisVoice; text: string; report: (result: "passed" | "failed") => void };

function DeviceSpeech({ voice, text, report }: LocalPlayback) {
  const { t, pack } = useI18n();
  const [state, setState] = useState<"idle" | "playing" | "failed">("idle");
  const active = useRef<{ utterance: SpeechSynthesisUtterance; timer: ReturnType<typeof setTimeout> } | null>(null);
  function stop() {
    const attempt = active.current;
    if (!attempt) return;
    active.current = null;
    clearTimeout(attempt.timer);
    attempt.utterance.onend = attempt.utterance.onerror = null;
    window.speechSynthesis.cancel();
  }
  useEffect(() => () => stop(), []);

  function play() {
    if (active.current) return;
    let utterance: SpeechSynthesisUtterance;
    try { utterance = new SpeechSynthesisUtterance(text); }
    catch { setState("failed"); report("failed"); return; }
    utterance.voice = voice;
    utterance.lang = voice.lang;
    const finish = (result: "passed" | "failed") => {
      const attempt = active.current;
      if (attempt?.utterance !== utterance) return;
      if (result === "failed") stop();
      else { active.current = null; clearTimeout(attempt.timer); }
      setState(result === "passed" ? "idle" : "failed");
      report(result);
    };
    active.current = { utterance, timer: setTimeout(() => finish("failed"), 60_000) };
    utterance.onend = () => finish("passed");
    utterance.onerror = () => finish("failed");
    setState("playing");
    try { window.speechSynthesis.speak(utterance); } catch { finish("failed"); }
  }

  return <div className="speech-control" data-testid="device-speech" data-state={state}>
    {state === "playing" ? (
      <button type="button" className="btn btn-secondary btn-sm speech-stop" onClick={() => { stop(); setState("idle"); }}>
        <StopIcon size={14} />{t("speak_stop")}
      </button>
    ) : (
      <button type="button" className="btn btn-subtle btn-sm speech-replay" onClick={play}>
        <VolumeIcon size={16} />{uiCopy(pack.code, "device_speech_listen")}
      </button>
    )}
    {state === "failed" && <span className="speech-note speech-failed" role="status">{t("speech_failed")}</span>}
  </div>;
}

/** Playback controls and preparation errors for the question on screen. */
export function SpeechControl({ url, failed, local }: { url: string | null | undefined; failed?: boolean; local?: LocalPlayback }) {
  const { t } = useI18n();
  const [playerState, setPlayerState] = useState<SpeechState>(speech.state);
  useEffect(() => speech.subscribe(setPlayerState), []);
  if (!url) {
    if (local) return <DeviceSpeech key={local.text} {...local} />;
    return failed ? <span className="speech-note speech-failed" role="status">{t("speech_failed")}</span> : null;
  }
  const state = url === speech.url ? playerState : "idle";
  const active = state === "loading" || state === "playing";
  return (
    <div className="speech-control" data-testid="speech" data-state={state}>
      {active ? (
        <button type="button" className="btn btn-secondary btn-sm speech-stop" onClick={() => speech.stop()} data-testid="speech-stop">
          <StopIcon size={14} />
          <span>{t("speak_stop")}</span>
        </button>
      ) : (
        <button type="button" className="btn btn-subtle btn-sm speech-replay" onClick={() => void speech.play(url)} data-testid="speech-replay">
          <VolumeIcon size={16} />
          <span>{t("speak_again")}</span>
        </button>
      )}
      {state === "loading" && <span className="speech-note" aria-live="polite">{t("speech_preparing")}</span>}
      {state === "failed" && <span className="speech-note speech-failed" role="status">{t("speech_failed")}</span>}
    </div>
  );
}
