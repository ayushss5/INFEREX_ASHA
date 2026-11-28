import { useState } from "react";
import { ArrowLeftIcon } from "../components/Icons";
import { Button, ErrorBanner } from "../components/ui";
import { registerWorker } from "../lib/api";
import type { Worker } from "../lib/types";
import { uiCopy } from "../shared/copy";
import { useI18n } from "../shared/i18n";

/** Once, before the first real visit: who is recording (her visits are saved under her name). */
export function WorkerSetup({ onDone, onBack }: { onDone: (w: Worker) => void; onBack?: () => void }) {
  const { t, pack } = useI18n();
  const [name, setName] = useState("");
  const [village, setVillage] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  return (
    <section className="worker-setup-card editorial-surface" aria-labelledby="worker-setup-heading">
      {onBack && (
        <button type="button" className="setup-back" onClick={onBack}>
          <ArrowLeftIcon size={16} />
          <span>{uiCopy(pack.code, "back")}</span>
        </button>
      )}
      <div className="worker-setup-head">
        <h2 id="worker-setup-heading">{t("setup_title")}</h2>
        <p className="worker-setup-hint">{uiCopy(pack.code, "setup_hint")}</p>
      </div>
      <form
        className="worker-setup"
        data-testid="worker-setup"
        onSubmit={(e) => {
          e.preventDefault();
          if (!name.trim() || busy) return;
          setBusy(true);
          setFailed(false);
          registerWorker(name.trim(), village.trim(), pack.code)
            .then(onDone)
            .catch(() => setFailed(true))
            .finally(() => setBusy(false));
        }}
      >
        <label className="field-group">
          <span className="field-group-label">{t("setup_name")}</span>
          <input
            className="text-input"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={60}
            required
            lang={pack.code}
            dir={pack.dir}
            autoComplete="name"
            data-testid="setup-name"
          />
        </label>
        <label className="field-group">
          <span className="field-group-label">{t("setup_village")}</span>
          <input
            className="text-input"
            value={village}
            onChange={(e) => setVillage(e.target.value)}
            maxLength={60}
            lang={pack.code}
            dir={pack.dir}
            data-testid="setup-village"
          />
        </label>
        {failed && <ErrorBanner message={t("setup_failed")} />}
        <div className="worker-setup-actions">
          <Button type="submit" variant="primary" size="lg" block disabled={busy || !name.trim()} data-testid="setup-continue">
            {busy ? uiCopy(pack.code, "loading") : t("setup_continue")}
          </Button>
        </div>
      </form>
    </section>
  );
}
