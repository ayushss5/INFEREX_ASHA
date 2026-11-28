import type { Capabilities } from "../lib/types";
import { useI18n } from "./i18n";

export const DEMO_BANNER = "DEMO MODE — sample lines and sample data; nothing here is a real visit.";

/** The demo banner (only when demo mode was chosen) and the warnings the worker must see in her own language. */
export function ModeBadge({ caps, fellBack, demo = caps.mode === "demo", onLeaveDemo }: {
  caps: Capabilities; fellBack?: boolean; demo?: boolean; onLeaveDemo?: () => void;
}) {
  const { t } = useI18n();
  const storage = caps.storage?.fallback ? <span className="storage-warning">{t("storage_fallback")}</span> : null;
  const fell = fellBack ? <span className="chip chip-warn" role="alert">{t("fell_back")}</span> : null;
  if (demo) {
    return (
      <div className="mode-badge mode-demo" role="status" data-testid="demo-banner">
        <strong lang="en">{DEMO_BANNER}</strong>
        <span>{t("demo_banner")}</span>
        {onLeaveDemo && <button className="leave-demo" onClick={onLeaveDemo}>{t("leave_demo")}</button>}
        {fell}
        {storage}
      </div>
    );
  }
  return (
    <div className="mode-badge mode-live" role="status" data-testid="live-banner">
      <strong>{t("live_chip", "Live")}</strong>
      {fell}
      {storage}
    </div>
  );
}
