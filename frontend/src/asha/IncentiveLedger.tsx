import { AlertCircleIcon, CheckCircleIcon, ClockIcon, RupeeIcon } from "../components/Icons";
import { EmptyState, SkeletonList, StatusPill } from "../components/ui";
import type { IncentiveSummary } from "../lib/types";
import { uiCopy } from "../shared/copy";
import { useI18n } from "../shared/i18n";

export function IncentiveLedger({
  summary,
  highlight,
  loading = false,
  variant = "summary",
}: {
  summary: IncentiveSummary | null;
  highlight?: boolean;
  loading?: boolean;
  variant?: "summary" | "full";
}) {
  const { t, pack } = useI18n();

  if (loading && !summary) {
    return (
      <section className="ledger-wrap" aria-label={uiCopy(pack.code, "nav_incentives")}>
        <SkeletonList rows={variant === "full" ? 3 : 1} />
      </section>
    );
  }
  if (!summary) return null;

  return (
    <section
      className={`ledger-wrap${variant === "full" ? " is-full" : ""}`}
      aria-live="polite"
      data-testid="ledger"
    >
      <div className={`ledger editorial-surface${highlight ? " is-updated" : ""}`}>
        <div className="ledger-grid">
          <div className="ledger-col">
            <span className="ledger-label">{t("incentive_earned")}</span>
            <span className="ledger-amount ledger-earned" data-testid="earned">₹{summary.earned_inr}</span>
          </div>
          <div className="ledger-col">
            <span className="ledger-label">{t("incentive_pending")}</span>
            <span className="ledger-amount ledger-pending" data-testid="pending">₹{summary.pending_inr}</span>
          </div>
          <div className="ledger-col">
            <span className="ledger-label">{t("incomplete_entries")}</span>
            <span className="ledger-amount" data-testid="incomplete">{summary.incomplete.length}</span>
          </div>
        </div>
        <p className="ledger-note">
          <span>{t("incentive_label")}</span>
          <span className="ledger-disclaimer-en" lang="en" data-testid="incentive-label">{summary.label}</span>
        </p>
      </div>

      {variant === "full" && (
        <div className="ledger-breakdown">
          {summary.completed.length === 0 && summary.pending.length === 0 && summary.incomplete.length === 0 ? (
            <EmptyState
              icon={<RupeeIcon size={22} />}
              title={uiCopy(pack.code, "incentives_empty")}
            />
          ) : (
            <>
              {summary.completed.length > 0 && (
                <div className="breakdown-group editorial-surface">
                  <h3>
                    <CheckCircleIcon size={16} />
                    <span>{uiCopy(pack.code, "incentives_completed_list")} ({summary.completed.length})</span>
                  </h3>
                  <ul className="breakdown-list">
                    {summary.completed.map((line) => (
                      <li key={`${line.visit_id}-${line.entry_id}`}>
                        <span>{t(`entry.${line.type}`, line.type)}</span>
                        <StatusPill tone="sage">₹{line.amount_inr}</StatusPill>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {summary.pending.length > 0 && (
                <div className="breakdown-group editorial-surface">
                  <h3>
                    <ClockIcon size={16} />
                    <span>{uiCopy(pack.code, "incentives_pending_list")} ({summary.pending.length})</span>
                  </h3>
                  <ul className="breakdown-list">
                    {summary.pending.map((line) => (
                      <li key={`${line.visit_id}-${line.entry_id}`}>
                        <span>{t(`entry.${line.type}`, line.type)}</span>
                        <StatusPill tone="marigold">₹{line.amount_inr}</StatusPill>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {summary.incomplete.length > 0 && (
                <div className="breakdown-group editorial-surface">
                  <h3>
                    <AlertCircleIcon size={16} />
                    <span>{uiCopy(pack.code, "incentives_incomplete_list")} ({summary.incomplete.length})</span>
                  </h3>
                  <ul className="breakdown-list">
                    {summary.incomplete.map((inc) => (
                      <li key={`${inc.visit_id}-${inc.entry_id}`}>
                        <span>{inc.reason}</span>
                        <StatusPill tone="vermilion">{t("visit_needs_check")}</StatusPill>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </section>
  );
}
