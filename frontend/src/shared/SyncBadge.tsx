import { useEffect, useState } from "react";
import { AlertCircleIcon, ClockIcon } from "../components/Icons";
import { outbox } from "../lib/outbox";
import { useI18n } from "./i18n";

export function SyncBadge() {
  const { t } = useI18n();
  const [counts, setCounts] = useState({ pending: 0, failed: 0 });
  useEffect(() => {
    const refresh = () => outbox.list().then((items) => setCounts({
      pending: items.filter((i) => i.state === "PENDING_SYNC").length,
      failed: items.filter((i) => i.state === "SYNC_FAILED").length,
    })).catch(() => {});
    refresh();
    window.addEventListener("bolo-outbox", refresh);
    return () => window.removeEventListener("bolo-outbox", refresh);
  }, []);
  if (!counts.pending && !counts.failed) return null;
  return (
    <div className="sync-badge" role="status" data-testid="sync-badge">
      {counts.pending > 0 && (
        <span className="sync-pill sync-pending">
          <ClockIcon size={14} />
          <span>{t("pending_sync")}: {counts.pending}</span>
        </span>
      )}
      {counts.failed > 0 && (
        <span className="sync-pill sync-failed">
          <AlertCircleIcon size={14} />
          <span>{t("sync_failed")}: {counts.failed}</span>
        </span>
      )}
    </div>
  );
}
