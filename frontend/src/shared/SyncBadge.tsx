import { useEffect, useState } from "react";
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
    <p className="sync-badge" role="status" data-testid="sync-badge">
      {counts.pending > 0 && <span className="sync-pending">{t("pending_sync")}: {counts.pending}</span>}
      {counts.failed > 0 && <span className="sync-failed">{t("sync_failed")}: {counts.failed}</span>}
    </p>
  );
}
