import type { ScenarioStep } from "../lib/types";
import { useI18n } from "../shared/i18n";

export function ClipPicker({ clips, disabled, onPick }: { clips: ScenarioStep[]; disabled?: boolean; onPick: (s: ScenarioStep) => void }) {
  const { t } = useI18n();
  if (!clips.length) return null;
  return (
    <div className="clip-picker" role="group" aria-label={t("choose_clip")}>
      <p className="clip-hint">{t("choose_clip")}</p>
      {clips.map((clip) => (
        <button key={clip.id} className="clip" disabled={disabled} onClick={() => onPick(clip)} data-clip={clip.id}>
          <span className="clip-text">{clip.transcript}</span>
          <span className="clip-tag">{t("scripted_tag")}{clip.audio_url && <span aria-hidden="true"> · ▶</span>}</span>
        </button>
      ))}
    </div>
  );
}
