import { useMemo, useState } from "react";
import { ChevronRightIcon, FileTextIcon, SearchIcon } from "../components/Icons";
import { EmptyState, ErrorBanner, SkeletonList, StatusPill } from "../components/ui";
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
}: {
  items: VisitListItem[] | null;
  loading?: boolean;
  error?: boolean;
  onRetry?: () => void;
  compact?: boolean;
  onViewAll?: () => void;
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

  return (
    <section className={`my-visits${compact ? " is-compact" : ""}`} data-testid="my-visits" aria-labelledby="my-visits-title">
      <div className="section-head">
        <h2 id="my-visits-title">{compact ? uiCopy(pack.code, "home_recent") : t("my_visits")}</h2>
        {compact && onViewAll && (items?.length ?? 0) > 0 && (
          <button type="button" className="btn btn-ghost btn-sm" onClick={onViewAll}>
            {uiCopy(pack.code, "home_view_all")} ({items!.length})
          </button>
        )}
      </div>

      {!compact && (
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
      )}

      {(loading && !items) || (items === null && !error) ? (
        <SkeletonList rows={compact ? 2 : 4} />
      ) : error && !items ? (
        <ErrorBanner
          message={uiCopy(pack.code, "visits_load_error")}
          retryLabel={t("retry")}
          onRetry={onRetry}
        />
      ) : (items?.length ?? 0) === 0 ? (
        <EmptyState
          icon={<FileTextIcon size={22} />}
          title={t("no_visits")}
          description={uiCopy(pack.code, "home_subtitle")}
        />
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
