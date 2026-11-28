import { useEffect, useState } from "react";
import { type SpeechState, speech } from "../shared/audio";
import { useI18n } from "../shared/i18n";

/** Stop / listen-again for the question on screen. Shown only when that question has audio. */
export function SpeechControl({ url }: { url: string | null | undefined }) {
  const { t } = useI18n();
  const [state, setState] = useState<SpeechState>(speech.state);
  useEffect(() => speech.subscribe(setState), []);
  if (!url) return null;
  const active = state === "loading" || state === "playing";
  return (
    <div className="speech-control" data-testid="speech" data-state={state}>
      {active ? (
        <button type="button" className="speech-stop" onClick={() => speech.stop()} data-testid="speech-stop">
          <span aria-hidden="true">■</span> {t("speak_stop")}
        </button>
      ) : (
        <button type="button" className="speech-replay" onClick={() => void speech.play(url)} data-testid="speech-replay">
          <span aria-hidden="true">▶</span> {t("speak_again")}
        </button>
      )}
      {state === "loading" && <span className="speech-note" aria-live="polite">{t("speech_preparing")}</span>}
      {state === "failed" && <span className="speech-note speech-failed" role="status">{t("speech_failed")}</span>}
    </div>
  );
}
