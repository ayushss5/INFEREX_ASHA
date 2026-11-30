import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { MobileBottomNav, TopNavbar, type AshaTab } from "../components/AppNav";
import { AlertCircleIcon, AlertTriangleIcon, ClipboardListIcon, ClockIcon, InfoIcon, RupeeIcon } from "../components/Icons";
import { StartupErrorScreen, StartupScreen } from "../components/StartupScreen";
import { ServerError, getCapabilities, getIncentives, getLanguage, getScenario, getWorkerById, listVisits } from "../lib/api";
import { type MicStatus, probeMic } from "../lib/audio/mic";
import type { Phase } from "../lib/conversation";
import { loadDraft, setDraftMode } from "../lib/lang";
import { type AppMode, initialMode } from "../lib/mode";
import { outbox, requestPersistentStorage } from "../lib/outbox";
import { startBackgroundSync } from "../lib/sync";
import type { Capabilities, IncentiveSummary, LanguagePackInfo, Scenario, VisitListItem, Worker } from "../lib/types";
import { DEMO_WORKER_FOR_LANG } from "../lib/worker";
import { uiCopy } from "../shared/copy";
import { I18nContext, makeI18n } from "../shared/i18n";
import { ModeBadge } from "../shared/ModeBadge";
import { SyncBadge } from "../shared/SyncBadge";
import { IncentiveLedger } from "./IncentiveLedger";
import { LanguageSelect } from "./LanguageSelect";
import { MyVisits } from "./MyVisits";
import { ProfileView } from "./ProfileView";
import { ServiceStatus, type ServiceChecks } from "./ServiceStatus";
import { VisitFlow } from "./VisitFlow";
import { WorkerSetup } from "./WorkerSetup";

const STATUS_POLL_MS = 30_000;
const STARTUP_MIN_MS = 850;

function isSameLocalDay(iso: string | null): boolean {
  if (!iso) return false;
  const d = new Date(iso);
  const now = new Date();
  return d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
}

export function AshaApp() {
  const [mode, setMode] = useState<AppMode>(() => initialMode());
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [lang, setLang] = useState<string | null>(null);
  const [pack, setPack] = useState<LanguagePackInfo | null>(null);
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [summary, setSummary] = useState<IncentiveSummary | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [visits, setVisits] = useState<VisitListItem[] | null>(null);
  const [visitsLoading, setVisitsLoading] = useState(false);
  const [visitsError, setVisitsError] = useState(false);
  const [outboxPending, setOutboxPending] = useState(0);
  const [worker, setWorker] = useState<Worker | null>(null);
  const [mic, setMic] = useState<MicStatus | null>(null);
  const [updated, setUpdated] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [apiReachable, setApiReachable] = useState<boolean | null>(null);
  const [checks, setChecks] = useState<ServiceChecks>({});
  const [extractionCheck, setExtractionCheck] = useState(0);
  const [fellBack, setFellBack] = useState(false);
  const [sttDown, setSttDown] = useState(false);
  const [tab, setTab] = useState<AshaTab>("home");
  const [visitPhase, setVisitPhase] = useState<Phase>("idle");
  const [visitSession, setVisitSession] = useState(0);
  const [autoStartKey, setAutoStartKey] = useState(0);
  const [statusExpanded, setStatusExpanded] = useState(false);
  const [bootAttempt, setBootAttempt] = useState(0);
  const [minStartupDone, setMinStartupDone] = useState(false);
  const loadedScopeRef = useRef<string | null>(null);
  const i18n = useMemo(() => (pack ? makeI18n(pack) : null), [pack]);

  useEffect(() => {
    const timer = window.setTimeout(() => setMinStartupDone(true), STARTUP_MIN_MS);
    return () => window.clearTimeout(timer);
  }, []);

  const demo = mode === "demo";

  useEffect(() => {
    setDraftMode(mode);
  }, [mode]);

  const recordServiceCheck = useCallback((service: keyof ServiceChecks, result: "passed" | "failed") => {
    setChecks((previous) => previous[service] === result ? previous : { ...previous, [service]: result });
    if (service === "gemma") setExtractionCheck((count) => count + 1);
  }, []);

  useEffect(() => {
    let current = true;
    // Keep the offline app shell usable from cached data. Only the live check can report services as reachable.
    void getCapabilities().then((snapshot) => { if (current) setCaps((fresh) => fresh ?? snapshot); }).catch(() => {});
    void probeMic().then(setMic);
    void requestPersistentStorage();
    startBackgroundSync();
    return () => { current = false; };
  }, []);

  useEffect(() => {
    const refreshOutbox = () => {
      outbox.list()
        .then((items) => setOutboxPending(items.filter((i) => i.state === "PENDING_SYNC" || i.state === "SYNC_FAILED").length))
        .catch(() => {});
    };
    refreshOutbox();
    window.addEventListener("bolo-outbox", refreshOutbox);
    return () => window.removeEventListener("bolo-outbox", refreshOutbox);
  }, []);

  useEffect(() => {
    let stopped = false;
    const check = () => getCapabilities(true)
      .then((fresh) => {
        if (stopped) return;
        setCaps(fresh);
        setApiReachable(true);
        if (sttDown && fresh.stt.live && lang && fresh.stt.languages?.includes(lang)) setSttDown(false);
      })
      .catch(() => { if (!stopped) setApiReachable(false); });
    void check();
    const timer = setInterval(check, sttDown ? 15_000 : STATUS_POLL_MS);
    const offline = () => setApiReachable(false);
    window.addEventListener("online", check);
    window.addEventListener("offline", offline);
    return () => {
      stopped = true;
      clearInterval(timer);
      window.removeEventListener("online", check);
      window.removeEventListener("offline", offline);
    };
  }, [lang, sttDown, bootAttempt, extractionCheck]);

  // a registered worker the server no longer knows (e.g. a fresh database) registers again
  useEffect(() => {
    if (demo || !worker) return;
    getWorkerById(worker.id).catch((e) => { if (e instanceof ServerError && e.status === 404) setWorker(null); });
  }, [demo, worker]);

  const workerId = !lang ? null : demo ? DEMO_WORKER_FOR_LANG[lang] ?? "demo-asha-1" : worker?.id ?? null;

  useEffect(() => {
    if (!lang) return;
    let current = true;
    getLanguage(lang).then((next) => { if (current) setPack(next); }).catch(() => { if (current) setLang(null); });
    if (demo) getScenario(lang).then((next) => { if (current) setScenario(next); }).catch(() => { if (current) setScenario(null); });
    else setScenario(null);
    return () => { current = false; };
  }, [lang, demo]);

  useEffect(() => {
    if (!workerId) {
      loadedScopeRef.current = null;
      setSummary(null);
      setVisits(null);
      return;
    }
    const scope = `${demo ? "demo" : "live"}:${workerId}`;
    if (loadedScopeRef.current !== scope) {
      loadedScopeRef.current = scope;
      setSummary(null);
      setVisits(null);
    }
    let current = true;
    setSummaryLoading(true);
    getIncentives(workerId)
      .then((s) => { if (current) setSummary(s); })
      .catch(() => { if (current) setSummary(null); })
      .finally(() => { if (current) setSummaryLoading(false); });

    setVisitsLoading(true);
    setVisitsError(false);
    listVisits({ worker_id: workerId, include_synthetic: demo ? undefined : "false" })
      .then((v) => { if (current) setVisits(v.slice(0, 50)); })
      .catch(() => { if (current) { setVisits(null); setVisitsError(true); } })
      .finally(() => { if (current) setVisitsLoading(false); });
    return () => { current = false; };
  }, [workerId, demo, refresh]);

  useEffect(() => {
    if (!pack) return;
    document.documentElement.lang = pack.code;
    document.documentElement.dir = pack.dir;
  }, [pack]);

  const choose = (m: AppMode) => {
    setMode(m);
    setDraftMode(m);
    setFellBack(false);
    setChecks({});
    setSttDown(false);
    setTab("home");
    setVisitPhase("idle");
  };

  const handleNav = (nextTab: AshaTab) => {
    if (nextTab === "record") {
      setTab("home");
      setAutoStartKey((k) => k + 1);
      return;
    }
    if (visitPhase === "saved") {
      setVisitPhase("idle");
      setVisitSession((session) => session + 1);
    }
    setTab(nextTab);
  };

  if (!caps && apiReachable === false) {
    return (
      <StartupErrorScreen
        onRetry={() => {
          setApiReachable(null);
          setBootAttempt((n) => n + 1);
        }}
      />
    );
  }

  if (!caps || !minStartupDone) {
    return <StartupScreen message="Preparing your workspace..." lang="en" />;
  }

  if (!lang) {
    return (
      <LanguageSelect
        languages={caps.languages}
        mode={mode}
        onChoose={(code, m) => {
          choose(m);
          setLang(code);
        }}
      />
    );
  }

  if (!pack || !i18n) {
    return <StartupScreen message={uiCopy(lang, "startup_preparing")} lang={lang} />;
  }

  const draft = loadDraft();
  const isVisitActive = Boolean(workerId) && visitPhase !== "idle";
  const isFocusedVisit = isVisitActive && visitPhase !== "saved";

  const workerName = demo ? i18n.t("worker_name") : worker?.display_name ?? "";
  const totalVisits = visits?.length ?? 0;
  const todayVisits = visits?.filter((v) => isSameLocalDay(v.visit.confirmed_at)).length ?? 0;
  const completeVisits = visits?.filter((v) => v.is_complete).length ?? 0;
  const attentionVisits = visits?.filter((v) => !v.is_complete).length ?? 0;
  const pendingCount = attentionVisits + outboxPending;
  const todayLabel = new Date().toLocaleDateString(pack.code === "en" ? "en-IN" : `${pack.code}-IN`, {
    weekday: "long",
    day: "numeric",
    month: "long",
  });

  return (
    <I18nContext.Provider value={i18n}>
      <div className={`asha-app${demo ? " is-demo" : ""}${isFocusedVisit ? " is-focused" : ""}`} lang={pack.code} dir={pack.dir}>
        <TopNavbar
          appName={i18n.t("app_name")}
          lang={pack.code}
          changeLangLabel={i18n.t("change_language")}
          active={isVisitActive ? "record" : tab}
          showLinks={Boolean(workerId) && !isFocusedVisit}
          hasAlert={pendingCount > 0 || apiReachable === false}
          onSelect={handleNav}
          onChangeLanguage={() => { setLang(null); setPack(null); setTab("home"); setVisitPhase("idle"); }}
          onToggleNotifications={() => {
            if (tab === "profile") setTab("home");
            else setStatusExpanded((open) => !open);
          }}
        />

        {workerId && (
          <div className={`status-strip${!demo && !fellBack && !caps.storage?.fallback && !isFocusedVisit ? " is-compact-row" : ""}`}>
            <ModeBadge caps={caps} fellBack={fellBack} demo={demo} onLeaveDemo={() => choose("live")} />
            {!isFocusedVisit && (
              <ServiceStatus
                key={statusExpanded ? "open" : "closed"}
                caps={caps}
                mic={mic}
                lang={pack.code}
                checks={checks}
                reachable={apiReachable === true}
                defaultOpen={statusExpanded}
              />
            )}
            <SyncBadge />
          </div>
        )}

        <main className="app-main">
          {!workerId ? (
            <WorkerSetup
              onDone={(w) => { setWorker(w); setTab("home"); }}
              onBack={() => { setLang(null); setPack(null); }}
            />
          ) : tab === "home" || isVisitActive ? (
            <div className={isVisitActive ? "active-visit-stack" : "home-stack"}>
              {/* Welcoming Dashboard Header (Home idle state only) */}
              {!isVisitActive && (
                <section className="dashboard-welcome" aria-label="Worker overview">
                  <div className="dashboard-welcome-main">
                    <p className="dashboard-date">{todayLabel}</p>
                    <h2 className="dashboard-greeting">
                      {uiCopy(pack.code, "home_greeting")}
                      {workerName ? (
                        <>
                          {", "}
                          <span data-testid="worker-name">{workerName}</span>
                        </>
                      ) : null}
                    </h2>
                    <p className="dashboard-subtitle">
                      {worker?.village ? `${worker.village} · ` : ""}
                      {uiCopy(pack.code, "home_welcome_subtitle")}
                    </p>
                  </div>
                </section>
              )}

              {/* Primary Start New Visit Action & Active Visit Flow */}
              <VisitFlow
                key={`${mode}:${pack.code}:${workerId}:${visitSession}`}
                caps={caps}
                scenario={scenario}
                workerId={workerId}
                mode={mode}
                startSignal={autoStartKey}
                draft={draft && draft.lang === pack.code ? draft : null}
                onFellBack={setFellBack}
                onSpeechUnavailable={() => setSttDown(true)}
                onMicStatus={setMic}
                onServiceCheck={recordServiceCheck}
                onPhaseChange={setVisitPhase}
                onExitHome={() => { setTab("home"); setVisitPhase("idle"); }}
                onSaved={() => { setRefresh((n) => n + 1); setUpdated(true); }}
              />

              {visitPhase === "saved" && (
                <IncentiveLedger summary={summary} highlight={updated} loading={summaryLoading} variant="summary" />
              )}

              {!isVisitActive && (
                <>
                  {/* Clean 3-Column Icon-Tile Overview matching reference while preserving all statistics */}
                  <section className="home-metrics" aria-label="Visit overview">
                    <div className="home-metric editorial-surface">
                      <span className="kpi-tile is-indigo" aria-hidden="true">
                        <ClipboardListIcon size={20} />
                      </span>
                      <div className="home-metric-body">
                        <span className="home-metric-label">{uiCopy(pack.code, "home_today")}</span>
                        <span className="home-metric-value">{visits === null ? "—" : todayVisits}</span>
                        {completeVisits > 0 && (
                          <span className="home-metric-sub">{uiCopy(pack.code, "home_complete")}: {completeVisits}</span>
                        )}
                      </div>
                    </div>

                    <div className="home-metric editorial-surface" data-testid="ledger">
                      <span className="kpi-tile is-saffron" aria-hidden="true">
                        <RupeeIcon size={20} />
                      </span>
                      <div className="home-metric-body">
                        <span className="home-metric-label">{i18n.t("incentive_earned")}</span>
                        <span className="home-metric-value is-sage" data-testid="earned">
                          {summary ? `₹${summary.earned_inr}` : summaryLoading ? "—" : "₹0"}
                        </span>
                        <span className="home-metric-sub">
                          {i18n.t("incentive_pending")}:{" "}
                          <strong data-testid="pending">{summary ? `₹${summary.pending_inr}` : "₹0"}</strong>
                          <span className="visually-hidden" data-testid="incomplete">{summary?.incomplete.length ?? 0}</span>
                        </span>
                      </div>
                    </div>

                    <div className="home-metric editorial-surface">
                      <span className="kpi-tile is-vermilion" aria-hidden="true">
                        <AlertTriangleIcon size={20} />
                      </span>
                      <div className="home-metric-body">
                        <span className="home-metric-label">{uiCopy(pack.code, "home_attention")}</span>
                        <span className="home-metric-value is-vermilion">{visits === null ? "—" : pendingCount}</span>
                      </div>
                    </div>
                  </section>

                  {summary && (
                    <p className="home-incentive-disclaimer">
                      <InfoIcon size={14} />
                      <span data-testid="incentive-label" lang="en">{summary.label}</span>
                    </p>
                  )}

                  {/* Real Reminders / Notices (only when real pending items exist) */}
                  {(attentionVisits > 0 || outboxPending > 0) && (
                    <section className="dashboard-reminders editorial-surface" aria-labelledby="reminders-heading">
                      <h3 id="reminders-heading">{uiCopy(pack.code, "home_reminders")}</h3>
                      <ul className="reminder-list">
                        {attentionVisits > 0 && (
                          <li className="reminder-item">
                            <span className="reminder-text">
                              <AlertCircleIcon size={16} className="reminder-icon is-vermilion" />
                              <span>{uiCopy(pack.code, "reminder_attention_prefix")} <strong>{attentionVisits}</strong></span>
                            </span>
                            <button type="button" className="btn btn-subtle btn-sm" onClick={() => setTab("visits")}>
                              {uiCopy(pack.code, "reminder_review")}
                            </button>
                          </li>
                        )}
                        {outboxPending > 0 && (
                          <li className="reminder-item">
                            <span className="reminder-text">
                              <ClockIcon size={16} className="reminder-icon is-marigold" />
                              <span>{uiCopy(pack.code, "reminder_sync_prefix")} <strong>{outboxPending}</strong></span>
                            </span>
                          </li>
                        )}
                      </ul>
                    </section>
                  )}

                  {/* Recent Visits Card */}
                  <MyVisits
                    items={visits}
                    loading={visitsLoading}
                    error={visitsError}
                    onRetry={() => setRefresh((n) => n + 1)}
                    compact
                    onViewAll={() => setTab("visits")}
                    onStartVisit={() => handleNav("record")}
                  />
                </>
              )}
            </div>
          ) : tab === "visits" ? (
            <MyVisits
              items={visits}
              loading={visitsLoading}
              error={visitsError}
              onRetry={() => setRefresh((n) => n + 1)}
              onStartVisit={() => handleNav("record")}
            />
          ) : tab === "incentives" ? (
            <IncentiveLedger
              summary={summary}
              highlight={updated}
              loading={summaryLoading}
              variant="full"
              dateLabel={todayLabel}
              onStartVisit={() => handleNav("record")}
            />
          ) : (
            <ProfileView
              worker={worker}
              demo={demo}
              caps={caps}
              mic={mic}
              checks={checks}
              reachable={apiReachable === true}
              onChangeLanguage={() => { setLang(null); setPack(null); setTab("home"); setVisitPhase("idle"); }}
              onToggleMode={() => choose("live")}
            />
          )}
        </main>

        {workerId && !isFocusedVisit && (
          <MobileBottomNav
            active={isVisitActive ? "record" : tab}
            lang={pack.code}
            onSelect={handleNav}
            visitCount={totalVisits}
          />
        )}
      </div>
    </I18nContext.Provider>
  );
}
