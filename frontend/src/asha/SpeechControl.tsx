import { useEffect, useState } from "react";
import { StopIcon, VolumeIcon } from "../components/Icons";
import { type SpeechState, speech } from "../shared/audio";
import { useI18n } from "../shared/i18n";

/** Playback controls and preparation errors for the question on screen. */
export function SpeechControl({ url, failed }: { url: string | null | undefined; failed?: boolean }) {
  const { t } = useI18n();
  const [playerState, setPlayerState] = useState<SpeechState>(speech.state);
  useEffect(() => speech.subscribe(setPlayerState), []);
  if (!url) return failed ? <span className="speech-note speech-failed" role="status">{t("speech_failed")}</span> : null;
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
