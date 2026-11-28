import type { VisitListItem } from "../lib/types";
import { ENTRY_FIELDS } from "../lib/types";
import { ENTRY_LABEL, FIELD_LABEL, LANG_LABEL, SOURCE_LABEL, STATUS_LABEL, pathLabel } from "./labels";

function Cell({ status, value, lang }: { status: string; value: string | number | null; lang: string }) {
  return (
    <td className={`sv-cell status-${status}`} data-status={status}>
      <span lang={lang}>{value ?? "—"}</span>
      <span className="sv-status">{STATUS_LABEL[status]}</span>
    </td>
  );
}

export function VisitDetail({ item, onClose }: { item: VisitListItem; onClose: () => void }) {
  const v = item.visit;
  return (
    <aside className="sv-detail" aria-label="Visit detail" data-testid="visit-detail">
      <header>
        <div>
          <h2>{item.worker_name} · <span lang={v.language}>{String(v.village.value ?? "—")}</span></h2>
          <p>{new Date(v.confirmed_at!).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })} · {LANG_LABEL[v.language] ?? v.language}
            {v.is_synthetic && <span className="demo-tag">Demo data</span>}</p>
        </div>
        <button className="sv-close" onClick={onClose} aria-label="Close detail">×</button>
      </header>
      <table className="sv-fields">
        <tbody>
          <tr><th scope="row">{FIELD_LABEL.households_visited}</th><Cell status={v.households_visited.status} value={v.households_visited.value} lang={v.language} /></tr>
          {v.entries.map((e, i) => (
            <tr key={e.id} className="sv-entry"><th scope="row">#{i + 1} {ENTRY_LABEL[e.type]}</th>
              <td>
                <table className="sv-subfields"><tbody>
                  {ENTRY_FIELDS.filter((f) => e[f] && (e[f].value !== null || e[f].status !== "missing" || ["age_years", "person_name", "relation"].includes(f) && e.type === "sick_referral"))
                    .map((f) => <tr key={f}><th scope="row">{FIELD_LABEL[f]}</th><Cell status={e[f].status} value={e[f].value} lang={v.language} /></tr>)}
                </tbody></table>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <section>
        <h3>Corrections</h3>
        {v.history.length === 0 ? <p className="sv-muted">No changes after the first description.</p> : (
          <ol className="sv-history" data-testid="history">
            {v.history.map((h, i) => (
              <li key={i}><strong>{pathLabel(h.path, v.entries)}</strong>: <span lang={v.language}>{h.old ?? "—"}</span> → <span lang={v.language}>{h.new ?? "unknown"}</span>
                <span className="sv-muted"> ({SOURCE_LABEL[h.source]})</span></li>
            ))}
          </ol>
        )}
      </section>
      <section>
        <h3>What the worker said</h3>
        <ol className="sv-transcript">{v.transcript.map((t, i) => <li key={i} lang={v.language}>{t}</li>)}</ol>
      </section>
    </aside>
  );
}
