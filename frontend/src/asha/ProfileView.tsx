import { Link } from "react-router-dom";
import {
  ActivityIcon,
  AlertCircleIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  CodeIcon,
  ExternalLinkIcon,
  GlobeIcon,
  SettingsIcon,
  ShieldIcon,
  UserIcon,
} from "../components/Icons";
import type { MicStatus } from "../lib/audio/mic";
import type { Capabilities, Worker } from "../lib/types";
import { uiCopy } from "../shared/copy";
import { useI18n } from "../shared/i18n";
import { serviceRows, type ServiceChecks } from "./ServiceStatus";

export function ProfileView({
  worker,
  demo,
  caps,
  mic,
  checks,
  reachable,
  onChangeLanguage,
  onToggleMode,
}: {
  worker: Worker | null;
  demo: boolean;
  caps: Capabilities;
  mic: MicStatus | null;
  checks: ServiceChecks;
  reachable: boolean;
  onChangeLanguage: () => void;
  onToggleMode: () => void;
}) {
  const { t, pack } = useI18n();
  const langName = caps.languages.find((l) => l.code === pack.code);
  const rows = serviceRows(caps, mic, pack.code, checks, reachable);
  const apiDown = rows.some((r) => r.key === "api" && r.level === "down");
  const problems = rows.filter((r) => r.level === "down" || r.level === "partial").length;
  const healthTone = apiDown ? "down" : problems > 0 ? "partial" : "ok";

  const healthTitle = apiDown
    ? "Server unreachable (offline)"
    : problems > 0
      ? `${problems} service ${problems === 1 ? "check needs" : "checks need"} attention`
      : uiCopy(pack.code, "profile_services_all_ok");

  const healthSub = apiDown
    ? uiCopy(pack.code, "profile_services_down_sub")
    : problems > 0
      ? uiCopy(pack.code, "profile_services_partial_sub")
      : uiCopy(pack.code, "profile_services_all_ok_sub");

  return (
    <section className="profile-view" aria-labelledby="profile-heading">
      <div className="profile-page-head">
        <span className="profile-head-bar" aria-hidden="true" />
        <div>
          <h2 id="profile-heading">{uiCopy(pack.code, "profile_title")}</h2>
          <p className="page-header-sub">{uiCopy(pack.code, "profile_subtitle")}</p>
        </div>
      </div>

      {/* Two-Column Top Cards Grid: Your Profile + App Settings */}
      <div className="profile-grid">
        <div className="profile-card editorial-surface">
          <h3 className="profile-card-title">
            <UserIcon size={18} />
            <span>{uiCopy(pack.code, "profile_your_profile")}</span>
          </h3>

          <div className="profile-identity">
            <div className="profile-avatar" aria-hidden="true">
              <UserIcon size={24} />
            </div>
            <div className="profile-identity-text">
              <p className="profile-name">{demo ? t("worker_name") : worker?.display_name ?? "—"}</p>
              <p className="profile-sub">
                {worker?.village ? `${worker.village} · ` : ""}
                {langName ? `${langName.name_native} (${langName.name_en})` : pack.code}
              </p>
            </div>
          </div>

          <div className="profile-rows">
            <button type="button" className="profile-row-btn" onClick={onChangeLanguage}>
              <span className="profile-row-left">
                <GlobeIcon size={17} />
                <span>{uiCopy(pack.code, "profile_language")}</span>
              </span>
              <span className="profile-row-right">
                <span>{langName ? `${langName.name_native}\u00a0·\u00a0${langName.name_en}` : pack.code}</span>
                <ChevronRightIcon size={16} />
              </span>
            </button>

            <div className="profile-row-static">
              <span className="profile-row-left">
                <ActivityIcon size={17} />
                <span>{uiCopy(pack.code, "profile_mode")}</span>
              </span>
              <span className={`profile-mode-pill ${demo ? "is-demo" : "is-live"}`}>
                <span className="profile-mode-dot" aria-hidden="true" />
                <span>{demo ? t("demo_data") : t("live_chip", "Live")}</span>
              </span>
            </div>
          </div>
        </div>

        <div className="profile-card editorial-surface">
          <h3 className="profile-card-title">
            <SettingsIcon size={18} />
            <span>{uiCopy(pack.code, "profile_app_settings")}</span>
          </h3>

          <div className="settings-list">
            <button type="button" className="settings-row-btn" onClick={onChangeLanguage}>
              <span className="settings-row-icon" aria-hidden="true"><GlobeIcon size={18} /></span>
              <span className="settings-row-copy">
                <strong>{t("change_language")}</strong>
                <span>{uiCopy(pack.code, "profile_lang_sub")}</span>
              </span>
              <ChevronRightIcon size={17} className="settings-row-chevron" />
            </button>

            {demo && (
              <button type="button" className="settings-row-btn" onClick={onToggleMode}>
                <span className="settings-row-icon" aria-hidden="true"><ActivityIcon size={18} /></span>
                <span className="settings-row-copy">
                  <strong>{t("leave_demo")}</strong>
                  <span>{t("live_chip", "Live")}</span>
                </span>
                <ChevronRightIcon size={17} className="settings-row-chevron" />
              </button>
            )}

            <div className="settings-row-link">
              <span className="settings-row-icon" aria-hidden="true"><ShieldIcon size={18} /></span>
              <span className="settings-row-copy">
                <strong>{uiCopy(pack.code, "profile_supervisor")}</strong>
                <span>{uiCopy(pack.code, "profile_supervisor_sub")}</span>
              </span>
              <Link to="/supervisor" className="btn btn-secondary btn-sm settings-open-btn">
                <span>{uiCopy(pack.code, "profile_open")}</span>
                <ExternalLinkIcon size={14} />
              </Link>
            </div>
          </div>
        </div>
      </div>

      {/* Truthful Service Health Summary Banner */}
      <div className={`profile-health-banner is-${healthTone}`} role="status">
        <div className="profile-health-label">
          <ActivityIcon size={19} />
          <span>{uiCopy(pack.code, "profile_services")}</span>
        </div>
        <div className="profile-health-state">
          <span className="profile-health-icon" aria-hidden="true">
            {healthTone === "ok" ? <CheckCircleIcon size={20} /> : <AlertCircleIcon size={20} />}
          </span>
          <div>
            <strong>{healthTitle}</strong>
            <p>{healthSub}</p>
          </div>
        </div>
      </div>

      {/* Expandable Technical Information (Diagnostics) */}
      {rows.length > 0 && (
        <details className="profile-diag editorial-surface" open>
          <summary className="profile-diag-summary">
            <span className="profile-diag-icon" aria-hidden="true">
              <CodeIcon size={19} />
            </span>
            <span className="profile-diag-head">
              <strong>{uiCopy(pack.code, "profile_diag_title")}</strong>
              <span>{uiCopy(pack.code, "profile_diag_sub")}</span>
            </span>
            <ChevronDownIcon size={18} className="profile-diag-chevron" />
          </summary>

          <dl className="profile-diag-list" lang="en">
            {rows.map((r, idx) => (
              <div
                key={r.key}
                className={`profile-diag-row is-${r.level}${idx % 2 === 0 ? " is-even" : ""}`}
                data-service={r.key}
                data-level={r.level}
              >
                <dt>{r.label}</dt>
                <dd>{r.note}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
    </section>
  );
}
