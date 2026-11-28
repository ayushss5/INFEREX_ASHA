import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeftIcon, DownloadIcon, FileTextIcon, ShieldIcon } from "../components/Icons";
import { EmptyState, ErrorBanner, SkeletonList, StatusPill } from "../components/ui";
import { csvUrl, getCapabilities, listVisits, listWorkers } from "../lib/api";
import type { Capabilities, VisitListItem, Worker } from "../lib/types";
import { ENTRY_LABEL, LANG_LABEL } from "./labels";
import { VisitDetail } from "./VisitDetail";

type Status = "" | "true" | "false";
const isoDaysAgo = (n: number) => new Date(Date.now() - n * 86_400_000).toISOString().slice(0, 10);

export function SupervisorPage() {
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [workersLoading, setWorkersLoading] = useState(true);
  const [workerId, setWorkerId] = useState("");
  const [from, setFrom] = useState(isoDaysAgo(30));
  const [to, setTo] = useState("");
  const [complete, setComplete] = useState<Status>("");
  // rows are stored with the filter key they were loaded for, so rows from a previous filter are never shown
  const [loaded, setLoaded] = useState<{ key: string; items: VisitListItem[] } | null>(null);
  const [error, setError] = useState(false);
  const [reloadTick, setReloadTick] = useState(0);
  const [storage, setStorage] = useState<Capabilities["storage"] | null>(null);
  const [supervisorAuth, setSupervisorAuth] = useState<boolean | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  // demo records (sample data, or anything recorded in demo mode) only when asked for: ?demo=1 or the switch
  const [showDemo, setShowDemo] = useState(() => new URLSearchParams(location.search).get("demo") === "1");
  const filters = useMemo(
    () => ({
      worker_id: workerId || undefined,
      date_from: from || undefined,
      date_to: to || undefined,
      complete: complete || undefined,
      include_synthetic: showDemo ? undefined : "false",
    }),
    [workerId, from, to, complete, showDemo],
  );

  useEffect(() => {
    document.documentElement.lang = "en";
    document.documentElement.dir = "ltr";
    getCapabilities()
      .then((c) => {
        setStorage(c.storage ?? null);
        setSupervisorAuth(Boolean((c as Capabilities & { supervisor_auth?: boolean }).supervisor_auth));
      })
      .catch(() => setStorage(null));
  }, []);

  useEffect(() => {
    setWorkersLoading(true);
    listWorkers(showDemo)
      .then(setWorkers)
      .catch(() => setError(true))
      .finally(() => setWorkersLoading(false));
    if (!showDemo && workerId.startsWith("demo-")) setWorkerId("");
  }, [showDemo, reloadTick]); // eslint-disable-line react-hooks/exhaustive-deps

  const key = JSON.stringify(filters);
  useEffect(() => {
    let current = true;
    listVisits(filters)
      .then((r) => {
        if (current) {
          setLoaded({ key, items: r });
          setError(false);
        }
      })
      .catch(() => current && setError(true));
    return () => { current = false; };
  }, [filters, key, reloadTick]);

  const items = loaded?.key === key ? loaded.items : null;
  const loading = items === null && !error;
  const chosen = items?.find((i) => i.visit.id === selected) ?? null;

  const totalCount = items?.length ?? 0;
  const completeCount = items?.filter((i) => i.is_complete).length ?? 0;
  const attentionCount = items?.filter((i) => !i.is_complete).length ?? 0;
  const activeWorkerCount = workers.length;

  return (
    <div className="sv">
      <header className="sv-head">
        <div className="sv-head-top">
          <div className="sv-head-brand">
            <h1>
              Bolo ASHA <span>Supervisor review</span>
            </h1>
            <div className="sv-head-meta">
              {storage && (
                storage.fallback ? (
                  <p className="sv-storage sv-error" role="alert">
                    Database unavailable: {storage.detail ?? "using local storage"}. New visits are kept on this server only.
                  </p>
                ) : (
                  <p className="sv-storage">
                    Records stored in {storage.provider === "supabase" ? "Supabase (PostgreSQL)" : storage.provider === "postgres" ? "PostgreSQL" : "local SQLite"}
                  </p>
                )
              )}
              {supervisorAuth !== null && (
                <StatusPill tone={supervisorAuth ? "sage" : "neutral"}>
                  <ShieldIcon size={13} />
                  <span>{supervisorAuth ? "Password protected" : "Development access"}</span>
                </StatusPill>
              )}
              {showDemo && <StatusPill tone="marigold">Demo records included</StatusPill>}
            </div>
          </div>

          <Link to="/" className="btn btn-secondary btn-sm sv-back-link">
            <ArrowLeftIcon size={15} />
            <span>ASHA worker app</span>
          </Link>
        </div>
        <div className="stitch" aria-hidden="true" />
      </header>

      <div className="sv-body">
        <nav className="sv-workers" aria-label="ASHA workers">
          <div className="sv-workers-head">
            <h2>ASHA workers</h2>
            <span className="sv-workers-count">{workers.length}</span>
          </div>
          {workersLoading && workers.length === 0 ? (
            <SkeletonList rows={3} />
          ) : (
            <ul>
              <li>
                <button
                  type="button"
                  aria-pressed={!workerId}
                  onClick={() => setWorkerId("")}
                >
                  <span className="sv-wname">All workers</span>
                </button>
              </li>
              {workers.map((w) => (
                <li key={w.id}>
                  <button
                    type="button"
                    aria-pressed={workerId === w.id}
                    onClick={() => setWorkerId(w.id)}
                    data-worker={w.id}
                  >
                    <span className="sv-wrow">
                      <span className="sv-wname">{w.display_name}</span>
                      {w.incomplete > 0 && <span className="sv-wbadge">{w.incomplete}</span>}
                    </span>
                    <span className="sv-wmeta">
                      {w.village ? <><span lang={w.language}>{w.village}</span> · </> : null}
                      {w.total} {w.total === 1 ? "visit" : "visits"}
                      {w.incomplete ? ` · ${w.incomplete} need attention` : ""}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </nav>

        <main className="sv-main">
          {/* Summary KPI strip computed strictly from loaded records */}
          <section className="sv-summary" aria-label="Review summary">
            <div className="sv-kpi editorial-surface">
              <span className="sv-kpi-label">Visits shown</span>
              <span className="sv-kpi-value">{items === null ? "—" : totalCount}</span>
            </div>
            <div className="sv-kpi editorial-surface">
              <span className="sv-kpi-label">Complete</span>
              <span className="sv-kpi-value is-sage">{items === null ? "—" : completeCount}</span>
            </div>
            <div className="sv-kpi editorial-surface">
              <span className="sv-kpi-label">Flagged records</span>
              <span className="sv-kpi-value is-vermilion">{items === null ? "—" : attentionCount}</span>
            </div>
            <div className="sv-kpi editorial-surface">
              <span className="sv-kpi-label">Workers listed</span>
              <span className="sv-kpi-value">{activeWorkerCount}</span>
            </div>
          </section>

          {/* Filter bar */}
          <form className="sv-filters editorial-surface" onSubmit={(e) => e.preventDefault()}>
            <label className="sv-date-field">
              <span>From</span>
              <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} data-testid="date-from" />
            </label>
            <label className="sv-date-field">
              <span>To</span>
              <input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
            </label>
            <fieldset className="sv-status-filter">
              <legend className="visually-hidden">Record status</legend>
              {([["", "All"], ["false", "Needs attention"], ["true", "Complete"]] as const).map(([v, label]) => (
                <label key={v} className={complete === v ? "is-on" : ""}>
                  <input type="radio" name="complete" value={v} checked={complete === v} onChange={() => setComplete(v)} />
                  <span>{label}</span>
                </label>
              ))}
            </fieldset>
            <label className="sv-demo-toggle">
              <input type="checkbox" checked={showDemo} onChange={(e) => setShowDemo(e.target.checked)} data-testid="show-demo" />
              <span>Include demo data</span>
            </label>
            <a className="btn btn-primary btn-sm sv-export" href={csvUrl(filters)} download data-testid="export">
              <DownloadIcon size={15} />
              <span>Export CSV</span>
            </a>
          </form>

          {error && (
            <ErrorBanner
              message="Could not load records. Check the connection and try again."
              retryLabel="Retry"
              onRetry={() => setReloadTick((n) => n + 1)}
            />
          )}

          {loading && <SkeletonList rows={5} />}

          {items && items.length === 0 && (
            <EmptyState
              icon={<FileTextIcon size={22} />}
              title="No visits match these filters"
              description={`Widen the date range, choose all workers${showDemo ? "" : ", or include demo data"}.`}
            />
          )}

          {items && items.length > 0 && (
            <div className="sv-table-wrap editorial-surface">
              <table className="sv-table" data-testid="visit-table">
                <caption className="visually-hidden">Confirmed visits, newest first</caption>
                <thead>
                  <tr>
                    <th scope="col">Date</th>
                    <th scope="col">Worker</th>
                    <th scope="col">Village</th>
                    <th scope="col" className="num">Houses</th>
                    <th scope="col">Entries</th>
                    <th scope="col">Status</th>
                    <th scope="col">Language</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((it) => (
                    <tr
                      key={it.visit.id}
                      className={selected === it.visit.id ? "is-selected" : ""}
                      data-complete={it.is_complete}
                    >
                      <td>{new Date(it.visit.confirmed_at!).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</td>
                      <td className="sv-worker-cell">{it.worker_name}</td>
                      <td lang={it.visit.language}>{String(it.visit.village.value ?? "—")}</td>
                      <td className="num">{String(it.visit.households_visited.value ?? "—")}</td>
                      <td className="sv-entries-cell">
                        <button type="button" className="sv-open" onClick={() => setSelected(it.visit.id)}>
                          {it.visit.entries.length > 0 ? (
                            <span className="sv-entry-chips">
                              {it.visit.entries.map((e) => (
                                <span key={e.id} className="sv-entry-chip">{ENTRY_LABEL[e.type] ?? e.type}</span>
                              ))}
                            </span>
                          ) : (
                            "—"
                          )}
                        </button>
                      </td>
                      <td>
                        <span className={`sv-stamp ${it.is_complete ? "ok" : "attn"}`}>
                          {it.is_complete ? "Complete" : "Needs attention"}
                        </span>
                      </td>
                      <td>
                        <span className="sv-lang-cell">
                          <span>{LANG_LABEL[it.visit.language] ?? it.visit.language}</span>
                          {it.visit.is_synthetic && <span className="demo-tag">Demo</span>}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </main>

        {chosen && <VisitDetail item={chosen} onClose={() => setSelected(null)} />}
      </div>
    </div>
  );
}
