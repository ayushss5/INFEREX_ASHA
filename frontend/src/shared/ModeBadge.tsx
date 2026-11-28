import { AlertCircleIcon } from "../components/Icons";
import type { Capabilities } from "../lib/types";
import { useI18n } from "./i18n";

export const DEMO_BANNER = "DEMO MODE — sample lines and sample data; nothing here is a real visit.";

/** Honest mode disclosure: Demo banner when demo is chosen; compact live/warning notices when live. */
export function ModeBadge({ caps, fellBack, demo = caps.mode === "demo", onLeaveDemo }: {
  caps: Capabilities; fellBack?: boolean; demo?: boolean; onLeaveDemo?: () => void;
}) {
  const { t } = useI18n();
  const storage = caps.storage?.fallback ? (
    <span className="mode-alert" role="alert">
      <AlertCircleIcon size={15} />
      <span>{t("storage_fallback")}</span>
    </span>
  ) : null;
  const fell = fellBack ? (
    <span className="mode-alert" role="alert">
      <AlertCircleIcon size={15} />
      <span>{t("fell_back")}</span>
    </span>
  ) : null;

  if (demo) {
    return (
      <div className="mode-badge mode-demo" role="status" data-testid="demo-banner">
        <div className="mode-demo-body">
          <strong lang="en">{DEMO_BANNER}</strong>
          <span>{t("demo_banner")}</span>
        </div>
        {onLeaveDemo && (
          <button type="button" className="btn btn-secondary btn-sm leave-demo" onClick={onLeaveDemo}>
            {t("leave_demo")}
          </button>
        )}
        {fell}
        {storage}
      </div>
    );
  }

  return (
    <div className="mode-badge mode-live" role="status" data-testid="live-banner">
      <span className="mode-live-dot" aria-hidden="true" />
      <strong>{t("live_chip", "Live")}</strong>
      {fell}
      {storage}
    </div>
  );
}
