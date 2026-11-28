import { useEffect, useMemo, useState } from "react";
import { csvUrl, getCapabilities, listVisits, listWorkers } from "../lib/api";
import type { Capabilities, VisitListItem, Worker } from "../lib/types";
import { ENTRY_LABEL, LANG_LABEL } from "./labels";
import { VisitDetail } from "./VisitDetail";

type Status = "" | "true" | "false";
const isoDaysAgo = (n: number) => new Date(Date.now() - n * 86_400_000).toISOString().slice(0, 10);

export function SupervisorPage() {
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [workerId, setWorkerId] = useState("");
  const [from, setFrom] = useState(isoDaysAgo(30));
  const [to, setTo] = useState("");
  const [complete, setComplete] = useState<Status>("");
  // rows are stored with the filter key they were loaded for, so rows from a previous filter are never shown
  const [loaded, setLoaded] = useState<{ key: string; items: VisitListItem[] } | null>(null);
  const [error, setError] = useState(false);
  const [storage, setStorage] = useState<Capabilities["storage"] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  // demo records (sample data, or anything recorded in demo mode) only when asked for: ?demo=1 or the switch
  const [showDemo, setShowDemo] = useState(() => new URLSearchParams(location.search).get("demo") === "1");
  const filters = useMemo(() => ({ worker_id: workerId || undefined, date_from: from || undefined, date_to: to || undefined,
    complete: complete || undefined, include_synthetic: showDemo ? undefined : "false" }),
    [workerId, from, to, complete, showDemo]);

  useEffect(() => {
    document.documentElement.lang = "en";
    document.documentElement.dir = "ltr";
    getCapabilities().then((c) => setStorage(c.storage ?? null)).catch(() => setStorage(null));
  }, []);
  useEffect(() => {
    listWorkers(showDemo).then(setWorkers).catch(() => setError(true));
    if (!showDemo && workerId.startsWith("demo-")) setWorkerId("");
  }, [showDemo]); // eslint-disable-line react-hooks/exhaustive-deps
  const key = JSON.stringify(filters);
  useEffect(() => {
    let current = true;
    listVisits(filters).then((r) => { if (current) { setLoaded({ key, items: r }); setError(false); } }).catch(() => current && setError(true));
    return () => { current = false; };
  }, [filters, key]);
  const items = loaded?.key === key ? loaded.items : null;

  const chosen = items?.find((i) => i.visit.id === selected) ?? null;
  return (
    <div className="sv">
      <header className="sv-head">
        <h1>Bolo ASHA <span>Supervisor review</span></h1>
        <p className="sv-banner">Incentive figures use illustrative sample rates, not NHM rates.{showDemo && " Demo records are shown, each marked Demo."}</p>
        {storage && (storage.fallback
          ? <p className="sv-storage sv-error" role="alert">Database unavailable: {storage.detail ?? "using local storage"}. New visits are kept on this server only.</p>
          : <p className="sv-storage">Records stored in {storage.provider === "supabase" ? "Supabase (PostgreSQL)" : storage.provider === "postgres" ? "PostgreSQL" : "local SQLite"}</p>)}
      </header>
      <div className="sv-body">
        <nav className="sv-workers" aria-label="ASHA workers">
          <h2>ASHA workers</h2>
          <ul>
            <li><button aria-pressed={!workerId} onClick={() => setWorkerId("")}>All workers</button></li>
            {workers.map((w) => (
              <li key={w.id}>
                <button aria-pressed={workerId === w.id} onClick={() => setWorkerId(w.id)} data-worker={w.id}>
                  <span className="sv-wname">{w.display_name}</span>
                  <span className="sv-wmeta"><span lang={w.language}>{w.village}</span> · {w.total} visits{w.incomplete ? ` · ${w.incomplete} need attention` : ""}</span>
                </button>
              </li>
            ))}
          </ul>
        </nav>
        <main className="sv-main">
          <form className="sv-filters" onSubmit={(e) => e.preventDefault()}>
            <label>From <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} data-testid="date-from" /></label>
            <label>To <input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
            <fieldset className="sv-status-filter">
              <legend className="visually-hidden">Record status</legend>
              {([["", "All"], ["false", "Needs attention"], ["true", "Complete"]] as const).map(([v, label]) => (
                <label key={v} className={complete === v ? "is-on" : ""}>
                  <input type="radio" name="complete" value={v} checked={complete === v} onChange={() => setComplete(v)} /> {label}
                </label>
              ))}
            </fieldset>
            <label className="sv-demo-toggle">
              <input type="checkbox" checked={showDemo} onChange={(e) => setShowDemo(e.target.checked)} data-testid="show-demo" /> Include demo data
            </label>
            <a className="sv-export" href={csvUrl(filters)} download data-testid="export">Export CSV</a>
          </form>
          {error && <p className="sv-error" role="alert">Could not load records. Check the connection and reload.</p>}
          {items && items.length === 0 && <p className="sv-muted">No visits match these filters. Widen the dates, choose all workers{showDemo ? "" : ", or include demo data"}.</p>}
          {items && items.length > 0 && (
            <table className="sv-table" data-testid="visit-table">
              <caption className="visually-hidden">Confirmed visits, newest first</caption>
              <thead><tr><th scope="col">Date</th><th scope="col">Worker</th><th scope="col">Village</th><th scope="col">Houses</th><th scope="col">Entries</th><th scope="col">Status</th><th scope="col">Language</th></tr></thead>
              <tbody>
                {items.map((it) => (
                  <tr key={it.visit.id} className={selected === it.visit.id ? "is-selected" : ""} data-complete={it.is_complete}>
                    <td>{new Date(it.visit.confirmed_at!).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</td>
                    <td>{it.worker_name}</td>
                    <td lang={it.visit.language}>{String(it.visit.village.value ?? "—")}</td>
                    <td className="num">{String(it.visit.households_visited.value ?? "—")}</td>
                    <td>
                      <button className="sv-open" onClick={() => setSelected(it.visit.id)}>
                        {it.visit.entries.map((e) => ENTRY_LABEL[e.type]).join(", ") || "—"}
                      </button>
                    </td>
                    <td><span className={`sv-stamp ${it.is_complete ? "ok" : "attn"}`}>{it.is_complete ? "Complete" : "Needs attention"}</span></td>
                    <td>{LANG_LABEL[it.visit.language] ?? it.visit.language}{it.visit.is_synthetic && <span className="demo-tag">Demo</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </main>
        {chosen && <VisitDetail item={chosen} onClose={() => setSelected(null)} />}
      </div>
    </div>
  );
}
