import { useMemo, useState } from "react";
import {
  ArrowRightIcon,
  ChevronRightIcon,
  ClipboardListIcon,
  ClockIcon,
  MicIcon,
  SearchIcon,
} from "../components/Icons";
import { Button, EmptyState, ErrorBanner, SkeletonList, StatusPill } from "../components/ui";
import type { VisitListItem } from "../lib/types";
import { uiCopy } from "../shared/copy";
import { useI18n } from "../shared/i18n";
import { VisitDetailSheet } from "./VisitDetailSheet";

type StatusFilter = "all" | "complete" | "attention";

function formatVisitDate(iso: string | null, lang: string) {
  if (!iso) return "";
  return new Date(iso).toLocaleString(lang === "en" ? "en-IN" : `${lang}-IN`, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function VisitCardRow({ item, onOpen }: { item: VisitListItem; onOpen: () => void }) {
  const { t, pack } = useI18n();
  const { visit, is_complete } = item;
  const village = visit.village.value ? String(visit.village.value) : null;
  const houses = visit.households_visited.value != null
    ? `${t("field.households_visited")}: ${visit.households_visited.value}`
    : null;
  const entries = visit.entries.map((e) => t(`entry.${e.type}`));
  const summary = [village, houses, ...entries].filter(Boolean).join(" · ");

  return (
    <li data-visit-id={visit.id}>
      <button type="button" className="visit-card" onClick={onOpen}>
        <div className="visit-card-main">
          <div className="visit-card-top">
            <span className="mv-when">{formatVisitDate(visit.confirmed_at, pack.code)}</span>
            {visit.is_synthetic && <span className="mv-demo">{t("demo_data")}</span>}
          </div>
          <span className="mv-what">{summary || "—"}</span>
        </div>
        <div className="visit-card-end">
          <StatusPill tone={is_complete ? "sage" : "vermilion"} className={`mv-status ${is_complete ? "is-complete" : "needs-check"}`}>
            {is_complete ? t("visit_complete") : t("visit_needs_check")}
          </StatusPill>
          <ChevronRightIcon size={18} className="visit-card-chevron" />
        </div>
      </button>
    </li>
  );
}

/** Dedicated My Visits screen with search, status filtering, and read-only visit inspection. */
export function MyVisits({
  items,
  loading,
  error,
  onRetry,
  compact = false,
  onViewAll,
  onStartVisit,
}: {
  items: VisitListItem[] | null;
  loading?: boolean;
  error?: boolean;
  onRetry?: () => void;
  compact?: boolean;
  onViewAll?: () => void;
  onStartVisit?: () => void;
}) {
  const { t, pack } = useI18n();
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [selected, setSelected] = useState<VisitListItem | null>(null);

  const filtered = useMemo(() => {
    if (!items) return [];
    const q = query.trim().toLowerCase();
    return items.filter(({ visit, is_complete }) => {
      if (statusFilter === "complete" && !is_complete) return false;
      if (statusFilter === "attention" && is_complete) return false;
      if (!q) return true;
      const haystack = [
        visit.village.value,
        ...visit.entries.flatMap((e) => [e.person_name.value, e.patient_name?.value, e.symptoms.value, e.vaccine.value, t(`entry.${e.type}`)]),
        ...visit.transcript,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [items, query, statusFilter, t]);

  const visible = compact ? (items ?? []).slice(0, 3) : filtered;

  if (compact) {
    return (
      <section className="my-visits is-compact recent-visits-card editorial-surface" data-testid="my-visits" aria-labelledby="my-visits-title">
        <div className="recent-visits-head">
          <h2 id="my-visits-title">
            <ClockIcon size={18} className="recent-visits-icon" />
            <span>{uiCopy(pack.code, "home_recent")}</span>
          </h2>
          {onViewAll && (
            <button type="button" className="recent-view-all" onClick={onViewAll}>
              <span>{uiCopy(pack.code, "home_view_all")}</span>
              <ArrowRightIcon size={14} />
            </button>
          )}
        </div>

        {(loading && !items) || (items === null && !error) ? (
          <SkeletonList rows={2} />
        ) : error && !items ? (
          <ErrorBanner
            message={uiCopy(pack.code, "visits_load_error")}
            retryLabel={t("retry")}
            onRetry={onRetry}
          />
        ) : (items?.length ?? 0) === 0 ? (
          <p className="recent-empty-text">{t("no_visits")}</p>
        ) : (
          <ol className="visit-card-list">
            {visible.map((item) => (
              <VisitCardRow key={item.visit.id} item={item} onOpen={() => setSelected(item)} />
            ))}
          </ol>
        )}

        {selected && <VisitDetailSheet item={selected} onClose={() => setSelected(null)} />}
      </section>
    );
  }

  return (
    <section className="my-visits" data-testid="my-visits" aria-labelledby="my-visits-title">
      <div className="page-header-with-icon">
        <span className="page-icon-tile is-saffron" aria-hidden="true">
          <ClipboardListIcon size={23} />
        </span>
        <div className="page-header-copy">
          <h2 id="my-visits-title">{uiCopy(pack.code, "nav_my_visits")}</h2>
          <p className="page-header-sub">{uiCopy(pack.code, "visits_subtitle")}</p>
        </div>
      </div>

      <div className="visits-controls">
        <label className="search-field">
          <SearchIcon size={17} className="search-icon" />
          <span className="visually-hidden">{uiCopy(pack.code, "visits_search")}</span>
          <input
            type="search"
            className="search-input"
            placeholder={uiCopy(pack.code, "visits_search")}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <div className="filter-pills" role="group" aria-label="Filter visits by status">
          {(
            [
              ["all", uiCopy(pack.code, "visits_filter_all")],
              ["complete", t("visit_complete")],
              ["attention", t("visit_needs_check")],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`filter-pill${statusFilter === key ? " is-active" : ""}`}
              aria-pressed={statusFilter === key}
              onClick={() => setStatusFilter(key)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {(loading && !items) || (items === null && !error) ? (
        <SkeletonList rows={4} />
      ) : error && !items ? (
        <ErrorBanner
          message={uiCopy(pack.code, "visits_load_error")}
          retryLabel={t("retry")}
          onRetry={onRetry}
        />
      ) : (items?.length ?? 0) === 0 ? (
        <div className="visits-empty-card">
          <div className="visits-empty-art" aria-hidden="true">
            <ClipboardListIcon size={40} strokeWidth={1.65} />
            <svg className="visits-empty-sparks" width="22" height="22" viewBox="0 0 22 22" fill="none">
              <path d="M5 13 11 4M11 14 18 9M13 18h6" stroke="#d9a441" strokeWidth="2.2" strokeLinecap="round" />
            </svg>
          </div>
          <h3>{t("no_visits")}</h3>
          <p>{uiCopy(pack.code, "home_subtitle")}</p>
          {onStartVisit && (
            <Button
              type="button"
              variant="primary"
              size="lg"
              className="visits-empty-cta"
              onClick={onStartVisit}
            >
              <MicIcon size={18} />
              <span>{t("start_visit")}</span>
            </Button>
          )}
        </div>
      ) : visible.length === 0 ? (
        <EmptyState
          icon={<SearchIcon size={22} />}
          title={uiCopy(pack.code, "visits_empty_filtered")}
        />
      ) : (
        <ol className="visit-card-list">
          {visible.map((item) => (
            <VisitCardRow key={item.visit.id} item={item} onOpen={() => setSelected(item)} />
          ))}
        </ol>
      )}

      {selected && <VisitDetailSheet item={selected} onClose={() => setSelected(null)} />}
    </section>
  );
}
