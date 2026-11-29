import {
  AlertCircleIcon,
  CheckCircleIcon,
  CheckIcon,
  ClockIcon,
  FileTextIcon,
  InfoIcon,
} from "../components/Icons";
import { Button, SkeletonList, StatusPill } from "../components/ui";
import type { IncentiveSummary } from "../lib/types";
import { uiCopy } from "../shared/copy";
import { useI18n } from "../shared/i18n";

export function IncentiveLedger({
  summary,
  highlight,
  loading = false,
  variant = "summary",
  dateLabel,
  onStartVisit,
}: {
  summary: IncentiveSummary | null;
  highlight?: boolean;
  loading?: boolean;
  variant?: "summary" | "full";
  dateLabel?: string;
  onStartVisit?: () => void;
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

  if (variant === "summary") {
    return (
      <section className="ledger-wrap" aria-live="polite" data-testid="ledger">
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
      </section>
    );
  }

  const hasEntries = summary.completed.length > 0 || summary.pending.length > 0 || summary.incomplete.length > 0;

  return (
    <section
      className="ledger-wrap is-full incentives-page"
      aria-live="polite"
      aria-labelledby="incentives-heading"
      data-testid="ledger"
    >
      <div className="page-header-editorial">
        {dateLabel && <p className="dashboard-date">{dateLabel}</p>}
        <h2 id="incentives-heading">{uiCopy(pack.code, "nav_incentives")}</h2>
        <p className="page-header-sub">{uiCopy(pack.code, "incentives_subtitle")}</p>
      </div>

      {/* Featured Saffron-Bordered Estimated Earnings Hero */}
      <div className={`inc-hero${highlight ? " is-updated" : ""}`}>
        <div className="inc-hero-left">
          <span className="inc-hero-label">{t("incentive_earned")}</span>
          <span className="inc-hero-amount" data-testid="earned">₹{summary.earned_inr}</span>
        </div>
        <div className="inc-hero-divider" aria-hidden="true" />
        <div className="inc-hero-right">
          <span className="inc-hero-info-icon" aria-hidden="true">
            <InfoIcon size={20} />
          </span>
          <div>
            <h3>{uiCopy(pack.code, "incentives_amount_title")}</h3>
            <p>{uiCopy(pack.code, "incentives_amount_desc")}</p>
          </div>
        </div>
      </div>

      {/* Two-Column Secondary Metrics */}
      <div className="inc-subgrid">
        <div className="inc-subcard editorial-surface">
          <span className="kpi-tile is-sage" aria-hidden="true">
            <CheckIcon size={20} />
          </span>
          <div className="inc-subcard-body">
            <span className="inc-subcard-label">{t("incentive_pending")}</span>
            <span className="inc-subcard-val is-saffron" data-testid="pending">₹{summary.pending_inr}</span>
          </div>
        </div>

        <div className="inc-subcard editorial-surface">
          <span className="kpi-tile is-indigo" aria-hidden="true">
            <FileTextIcon size={20} />
          </span>
          <div className="inc-subcard-body">
            <span className="inc-subcard-label">{t("incomplete_entries")}</span>
            <span className="inc-subcard-val" data-testid="incomplete">{summary.incomplete.length}</span>
          </div>
        </div>
      </div>

      {/* Explicit Illustrative Disclaimer Strip */}
      <div className="inc-disclaimer" role="note">
        <InfoIcon size={17} className="inc-disclaimer-icon" />
        <p>
          {pack.code !== "en" && <span>{t("incentive_label")} — </span>}
          <strong lang="en" data-testid="incentive-label">{summary.label}</strong>
        </p>
      </div>

      {/* Detailed Entry Breakdown when populated */}
      {hasEntries && (
        <div className="ledger-breakdown">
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
        </div>
      )}

      {/* Record a Visit CTA */}
      {onStartVisit && (
        <div className="inc-cta-block">
          <Button type="button" variant="primary" size="lg" className="inc-cta-btn" onClick={onStartVisit}>
            <FileTextIcon size={18} />
            <span>{uiCopy(pack.code, "incentives_record_cta")}</span>
          </Button>
          <p className="inc-cta-hint">{uiCopy(pack.code, "incentives_record_hint")}</p>
        </div>
      )}
    </section>
  );
}
