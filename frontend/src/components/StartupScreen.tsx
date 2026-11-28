import { memo } from "react";
import { AlertCircleIcon, HeartPulseIcon, RefreshIcon } from "./Icons";
import { Button } from "./ui";

/**
 * Minimal branded startup screen shown only during actual application initialization
 * (loading capabilities or initial language pack). No artificial delays.
 */
export const StartupScreen = memo(function StartupScreen({
  message = "Preparing your workspace...",
  lang = "en",
}: {
  message?: string;
  lang?: string;
}) {
  return (
    <main className="startup-screen booting" aria-busy="true" lang={lang} data-testid="startup-screen">
      <div className="startup-card">
        <div className="startup-logo" aria-hidden="true">
          <HeartPulseIcon size={28} />
        </div>
        <div className="startup-brand-wrap">
          <h1 className="startup-brand" lang="en">Bolo ASHA</h1>
          <div className="stitch startup-stitch" aria-hidden="true" />
        </div>
        <div className="startup-progress" aria-hidden="true">
          <span className="startup-progress-bar" />
        </div>
        <p className="startup-message" role="status" aria-live="polite">{message}</p>
      </div>
    </main>
  );
});

/**
 * Clean initialization error screen with direct retry and reload recovery.
 */
export function StartupErrorScreen({ onRetry }: { onRetry: () => void }) {
  return (
    <main className="startup-screen boot-error" lang="en" data-testid="startup-error">
      <div className="startup-error-card">
        <div className="startup-error-head">
          <div className="startup-logo is-error" aria-hidden="true">
            <AlertCircleIcon size={26} />
          </div>
          <div>
            <h1 className="startup-brand">Bolo ASHA</h1>
            <p className="startup-error-sub">Connection required to start</p>
          </div>
        </div>
        <p className="startup-error-text" role="alert">
          Cannot reach the Bolo ASHA server right now. Check your connection and try again.
        </p>
        <div className="startup-error-actions">
          <Button type="button" variant="primary" onClick={onRetry} data-testid="startup-retry">
            <RefreshIcon size={16} />
            <span>Try again</span>
          </Button>
          <Button type="button" variant="secondary" onClick={() => window.location.reload()}>
            Reload page
          </Button>
        </div>
      </div>
    </main>
  );
}
