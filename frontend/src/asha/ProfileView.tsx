import { Link } from "react-router-dom";
import { GlobeIcon, ShieldIcon, UserIcon } from "../components/Icons";
import { Button, StatusPill } from "../components/ui";
import type { MicStatus } from "../lib/audio/mic";
import type { Capabilities, Worker } from "../lib/types";
import { uiCopy } from "../shared/copy";
import { useI18n } from "../shared/i18n";
import { ServiceStatus, type ServiceChecks } from "./ServiceStatus";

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

  return (
    <section className="profile-view" aria-labelledby="profile-heading">
      <div className="section-head">
        <h2 id="profile-heading">{uiCopy(pack.code, "profile_title")}</h2>
      </div>

      <div className="profile-card editorial-surface">
        <div className="profile-identity">
          <div className="profile-avatar" aria-hidden="true">
            <UserIcon size={24} />
          </div>
          <div>
            <p className="profile-name">{demo ? t("worker_name") : worker?.display_name ?? "—"}</p>
            <p className="profile-sub">
              {worker?.village ? `${worker.village} · ` : ""}
              {langName ? `${langName.name_native} (${langName.name_en})` : pack.code}
            </p>
          </div>
        </div>

        <dl className="profile-dl">
          <div>
            <dt>{uiCopy(pack.code, "profile_language")}</dt>
            <dd>{langName ? `${langName.name_native} · ${langName.name_en}` : pack.code}</dd>
          </div>
          <div>
            <dt>{uiCopy(pack.code, "profile_mode")}</dt>
            <dd>
              <StatusPill tone={demo ? "marigold" : "sage"}>
                {demo ? t("demo_data") : t("live_chip", "Live")}
              </StatusPill>
            </dd>
          </div>
        </dl>

        <div className="profile-actions">
          <Button type="button" variant="secondary" onClick={onChangeLanguage}>
            <GlobeIcon size={16} />
            <span>{t("change_language")}</span>
          </Button>
          {demo && (
            <Button type="button" variant="primary" onClick={onToggleMode}>
              {t("leave_demo")}
            </Button>
          )}
        </div>
      </div>

      <div className="profile-section">
        <h3 className="profile-section-title">{uiCopy(pack.code, "profile_services")}</h3>
        <ServiceStatus caps={caps} mic={mic} lang={pack.code} checks={checks} reachable={reachable} defaultOpen />
      </div>

      <div className="profile-card editorial-surface">
        <Link to="/supervisor" className="profile-supervisor-link">
          <span className="profile-supervisor-left">
            <ShieldIcon size={18} />
            <span>{uiCopy(pack.code, "profile_supervisor")}</span>
          </span>
          <span lang="en">/supervisor</span>
        </Link>
      </div>
    </section>
  );
}
