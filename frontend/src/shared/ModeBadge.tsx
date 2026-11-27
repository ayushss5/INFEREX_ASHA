import type { Capabilities } from "../lib/types";
import { useI18n } from "./i18n";

export const DEMO_BANNER = "DEMO MODE — scripted speech and rule-based extraction.";

export function ModeBadge({ caps, fellBack }: { caps: Capabilities; fellBack?: boolean }) {
  const { t } = useI18n();
  const fallback = caps.storage?.fallback ? <span className="storage-warning">{t("storage_fallback")}</span> : null;
  if (caps.mode === "demo") {
    return (
      <div className="mode-badge mode-demo" role="status">
        <strong lang="en">{DEMO_BANNER}</strong>
        <span>{t("demo_banner")}</span>
        {fallback}
      </div>
    );
  }
  const chips = [
    ["STT", caps.stt], ["Extraction", caps.extraction], ["TTS", caps.tts],
  ] as const;
  return (
    <div className="mode-badge mode-live" role="status">
      {chips.map(([label, c]) => (
        <span key={label} className={c.live ? "chip chip-live" : "chip"} lang="en">
          {label}: {c.live ? `${t("live_chip")} · ${c.provider}` : `demo · ${c.provider}`}
        </span>
      ))}
      {fellBack && <span className="chip chip-warn">{t("fell_back")}</span>}
      {caps.external_audio && <span className="external-notice">{t("external_audio_notice")}</span>}
      {fallback}
    </div>
  );
}
