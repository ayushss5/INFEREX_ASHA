import { useEffect, useRef } from "react";
import { ShieldIcon, XIcon } from "../components/Icons";
import { StatusPill } from "../components/ui";
import { ENTRY_FIELDS, type Entry, type VisitListItem } from "../lib/types";
import {
  ENTRY_LABEL,
  FIELD_LABEL,
  LANG_LABEL,
  REQUIRED_BY_TYPE,
  SOURCE_LABEL,
  STATUS_LABEL,
  UTTERANCE_SOURCE_LABEL,
  formatSupervisorValue,
  pathLabel,
} from "./labels";

function Cell({ status, value, lang, isEnum = false }: {
  status: string;
  value: string | number | null;
  lang: string;
  isEnum?: boolean;
}) {
  return (
    <td className={`sv-cell status-${status}`} data-status={status}>
      <span lang={isEnum ? "en" : lang}>{value ?? "—"}</span>
      <span className="sv-status">{STATUS_LABEL[status] ?? status}</span>
    </td>
  );
}

function visibleEntryFields(e: Entry) {
  const required = new Set(REQUIRED_BY_TYPE[e.type] ?? []);
  // Programme visits also require referred_to if symptoms/danger signs were reported
  if (["pregnancy", "newborn", "child"].includes(e.type) && e.symptoms?.value !== null && e.symptoms?.value !== undefined) {
    required.add("referred_to");
  }
  // as the backend's required_fields: a relative named by their own name ("my mother Sita") needs no other named
  // person, and a confirmed destination already says whether she referred them
  if (e.type === "sick_referral" && e.patient_name?.value != null && e.person_name?.value == null) required.delete("person_name");
  if (e.type === "sick_referral" && e.referred_to?.status === "confirmed") required.delete("referred");
  return ENTRY_FIELDS.filter((f) => {
    const fld = e[f];
    if (!fld) return false;
    return fld.value !== null || fld.status !== "missing" || required.has(f);
  });
}

export function VisitDetail({ item, onClose }: { item: VisitListItem; onClose: () => void }) {
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const v = item.visit;

  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      previouslyFocused?.focus?.();
    };
  }, [onClose]);

  return (
    <aside className="sv-detail" aria-label="Visit detail" data-testid="visit-detail">
      <header className="sv-detail-head">
        <div className="sv-detail-title">
          <h2>
            {item.worker_name} · <span lang={v.language}>{String(v.village.value ?? "—")}</span>
          </h2>
          <p className="sv-detail-meta">
            <span>
              {new Date(v.confirmed_at!).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })} ·{" "}
              {LANG_LABEL[v.language] ?? v.language}
            </span>
            <StatusPill tone={item.is_complete ? "sage" : "vermilion"}>
              {item.is_complete ? "Complete" : "Needs attention"}
            </StatusPill>
            {v.is_synthetic && <span className="demo-tag">Demo data</span>}
          </p>
        </div>
        <button
          ref={closeRef}
          type="button"
          className="sv-close"
          onClick={onClose}
          aria-label="Close detail"
        >
          <XIcon size={18} />
        </button>
      </header>

      <p className="sv-readonly">
        <ShieldIcon size={14} />
        <span>Confirmed visit record (read-only)</span>
      </p>

      <div className="sv-detail-body">
        <table className="sv-fields">
          <tbody>
            <tr>
              <th scope="row">{FIELD_LABEL.village}</th>
              <Cell status={v.village.status} value={v.village.value} lang={v.language} />
            </tr>
            <tr>
              <th scope="row">{FIELD_LABEL.households_visited}</th>
              <Cell status={v.households_visited.status} value={v.households_visited.value} lang={v.language} />
            </tr>
            {v.entries.map((e, i) => (
              <tr key={e.id} className="sv-entry">
                <th scope="row">
                  <span className="sv-entry-idx">#{i + 1}</span> {ENTRY_LABEL[e.type] ?? e.type}
                </th>
                <td>
                  <table className="sv-subfields">
                    <tbody>
                      {visibleEntryFields(e).map((f) => {
                        const formatted = formatSupervisorValue(f, e[f].value);
                        const isEnum = f === "relation" || f === "delivery_place" || f === "breastfeeding" || f === "immunization_up_to_date" || f === "referred";
                        return (
                          <tr key={f}>
                            <th scope="row">{FIELD_LABEL[f] ?? f}</th>
                            <Cell status={e[f].status} value={formatted} lang={v.language} isEnum={isEnum} />
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        <section className="sv-detail-section">
          <h3>Corrections</h3>
          {v.history.length === 0 ? (
            <p className="sv-muted">No changes after the first description.</p>
          ) : (
            <ol className="sv-history" data-testid="history">
              {v.history.map((h, i) => (
                <li key={i}>
                  <strong>{pathLabel(h.path, v.entries)}</strong>:{" "}
                  <span lang={v.language}>{h.old ?? "—"}</span> →{" "}
                  <span lang={v.language}>{h.new ?? "unknown"}</span>
                  <span className="sv-muted"> ({SOURCE_LABEL[h.source] ?? h.source})</span>
                </li>
              ))}
            </ol>
          )}
        </section>

        <section className="sv-detail-section">
          <h3>What the worker said</h3>
          {v.transcript.length === 0 ? (
            <p className="sv-muted">No transcript lines recorded.</p>
          ) : (
            <ol className="sv-transcript">
              {v.transcript.map((line, i) => {
                const src = v.transcript_sources?.[i];
                return (
                  <li key={i}>
                    <span lang={v.language}>{line}</span>
                    {src && (
                      <span className="sv-src-tag">{UTTERANCE_SOURCE_LABEL[src] ?? src}</span>
                    )}
                  </li>
                );
              })}
            </ol>
          )}
        </section>
      </div>
    </aside>
  );
}
