import type { IncentiveSummary } from "../lib/types";
import { useI18n } from "../shared/i18n";

export function IncentiveLedger({ summary, highlight }: { summary: IncentiveSummary | null; highlight?: boolean }) {
  const { t } = useI18n();
  if (!summary) return null;
  return (
    <section className={`ledger${highlight ? " is-updated" : ""}`} aria-live="polite" data-testid="ledger">
      <div className="ledger-col">
        <span className="ledger-label">{t("incentive_earned")}</span>
        <span className="ledger-amount" data-testid="earned">₹{summary.earned_inr}</span>
      </div>
      <div className="ledger-col">
        <span className="ledger-label">{t("incentive_pending")}</span>
        <span className="ledger-amount ledger-pending" data-testid="pending">₹{summary.pending_inr}</span>
      </div>
      <div className="ledger-col">
        <span className="ledger-label">{t("incomplete_entries")}</span>
        <span className="ledger-amount" data-testid="incomplete">{summary.incomplete.length}</span>
      </div>
      <p className="ledger-note">
        <span>{t("incentive_label")}</span> · <span lang="en" data-testid="incentive-label">{summary.label}</span>
      </p>
    </section>
  );
}
