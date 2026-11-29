import { useState } from "react";
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  CloudUploadIcon,
  CoinsIcon,
  FileTextIcon,
  IdCardIcon,
  InfoIcon,
  MapPinIcon,
  MicIcon,
  UserIcon,
} from "../components/Icons";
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
    <section className="worker-setup-shell" aria-labelledby="worker-setup-heading">
      {onBack && (
        <button type="button" className="setup-back" onClick={onBack}>
          <ArrowLeftIcon size={16} />
          <span>{uiCopy(pack.code, "back")}</span>
        </button>
      )}

      <div className="worker-setup-banner">
        <div className="setup-icon-tile" aria-hidden="true">
          <IdCardIcon size={28} />
          <svg className="setup-sparks" width="18" height="18" viewBox="0 0 18 18" fill="none">
            <path d="M4 11 10 3M9 12 15 8M11 15h5" stroke="#d9a441" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </div>
        <div className="worker-setup-head">
          <h2 id="worker-setup-heading">{t("setup_title")}</h2>
          <p className="worker-setup-hint">{uiCopy(pack.code, "setup_subtitle")}</p>
        </div>
      </div>

      <div className="stitch setup-stitch" aria-hidden="true" />

      <div className="worker-setup-card editorial-surface">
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
            <span className="field-group-label-row">
              <UserIcon size={17} className="field-group-icon" />
              <span className="field-group-label">{t("setup_name")}</span>
              <span className="req-star" aria-hidden="true">*</span>
            </span>
            <input
              className="text-input"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={uiCopy(pack.code, "setup_name_placeholder")}
              maxLength={60}
              required
              lang={pack.code}
              dir={pack.dir}
              autoComplete="name"
              data-testid="setup-name"
            />
          </label>

          <label className="field-group">
            <span className="field-group-label-row">
              <MapPinIcon size={17} className="field-group-icon" />
              <span className="field-group-label">{t("setup_village")}</span>
            </span>
            <input
              className="text-input"
              value={village}
              onChange={(e) => setVillage(e.target.value)}
              placeholder={uiCopy(pack.code, "setup_village_placeholder")}
              maxLength={60}
              lang={pack.code}
              dir={pack.dir}
              data-testid="setup-village"
            />
          </label>

          <div className="setup-info-box" role="note">
            <InfoIcon size={17} className="setup-info-icon" />
            <span>{uiCopy(pack.code, "setup_hint")}</span>
          </div>

          {failed && <ErrorBanner message={t("setup_failed")} />}

          <div className="worker-setup-actions">
            <Button
              type="submit"
              variant="primary"
              size="lg"
              block
              disabled={busy || !name.trim()}
              data-testid="setup-continue"
              className="setup-submit-btn"
            >
              <span>{busy ? uiCopy(pack.code, "loading") : t("setup_continue")}</span>
              <ArrowRightIcon size={17} />
            </Button>
          </div>
        </form>
      </div>

      <ul className="setup-caps" aria-label="Application workflow">
        <li>
          <span className="setup-cap-icon" aria-hidden="true"><MicIcon size={16} /></span>
          <span>{uiCopy(pack.code, "cap_speak")}</span>
        </li>
        <li>
          <span className="setup-cap-icon" aria-hidden="true"><FileTextIcon size={16} /></span>
          <span>{uiCopy(pack.code, "cap_record")}</span>
        </li>
        <li>
          <span className="setup-cap-icon" aria-hidden="true"><CloudUploadIcon size={16} /></span>
          <span>{uiCopy(pack.code, "cap_save")}</span>
        </li>
        <li>
          <span className="setup-cap-icon" aria-hidden="true"><CoinsIcon size={16} /></span>
          <span>{uiCopy(pack.code, "cap_incentives")}</span>
        </li>
      </ul>
    </section>
  );
}
