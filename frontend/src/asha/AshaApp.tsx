import { useCallback, useEffect, useState } from "react";
import { ServerError, getCapabilities, getIncentives, getLanguage, getScenario, getWorkerById } from "../lib/api";
import { type MicStatus, probeMic } from "../lib/audio/mic";
import { loadDraft, setDraftMode } from "../lib/lang";
import { type AppMode, initialMode } from "../lib/mode";
import { requestPersistentStorage } from "../lib/outbox";
import { startBackgroundSync } from "../lib/sync";
import type { Capabilities, IncentiveSummary, LanguagePackInfo, Scenario, Worker } from "../lib/types";
import { DEMO_WORKER_FOR_LANG } from "../lib/worker";
import { I18nContext, makeI18n } from "../shared/i18n";
import { ModeBadge } from "../shared/ModeBadge";
import { SyncBadge } from "../shared/SyncBadge";
import { IncentiveLedger } from "./IncentiveLedger";
import { LanguageSelect } from "./LanguageSelect";
import { MyVisits } from "./MyVisits";
import { ServiceStatus, type ServiceChecks } from "./ServiceStatus";
import { VisitFlow } from "./VisitFlow";
import { WorkerSetup } from "./WorkerSetup";

const STATUS_POLL_MS = 30_000;

export function AshaApp() {
  const [mode, setMode] = useState<AppMode>(() => initialMode());
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [lang, setLang] = useState<string | null>(null);
  const [pack, setPack] = useState<LanguagePackInfo | null>(null);
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [summary, setSummary] = useState<IncentiveSummary | null>(null);
  const [worker, setWorker] = useState<Worker | null>(null);
  const [mic, setMic] = useState<MicStatus | null>(null);
  const [updated, setUpdated] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [apiReachable, setApiReachable] = useState<boolean | null>(null);
  const [checks, setChecks] = useState<ServiceChecks>({});
  const [fellBack, setFellBack] = useState(false);
  const [sttDown, setSttDown] = useState(false);
  const demo = mode === "demo";
  setDraftMode(mode);
  const recordServiceCheck = useCallback((service: keyof ServiceChecks, result: "passed" | "failed") => {
    setChecks((previous) => previous[service] === result ? previous : { ...previous, [service]: result });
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
  }, [lang, sttDown]);
  // a registered worker the server no longer knows (e.g. a fresh database) registers again
  useEffect(() => {
    if (demo || !worker) return;
    // her own registration only: the full worker list is the supervisor's (password-protected in production)
    getWorkerById(worker.id).catch((e) => { if (e instanceof ServerError && e.status === 404) setWorker(null); });
  }, [demo, worker]);

  const workerId = demo ? DEMO_WORKER_FOR_LANG[lang ?? ""] ?? "demo-asha-1" : worker?.id ?? null;
  useEffect(() => {
    if (!lang) return;
    let current = true;
    getLanguage(lang).then((next) => { if (current) setPack(next); }).catch(() => { if (current) setLang(null); });
    if (demo) getScenario(lang).then((next) => { if (current) setScenario(next); }).catch(() => { if (current) setScenario(null); });
    else setScenario(null);
    return () => { current = false; };
  }, [lang, demo]);
  useEffect(() => {
    if (!workerId) { setSummary(null); return; }
    getIncentives(workerId).then(setSummary).catch(() => setSummary(null));
  }, [workerId, refresh]);
  useEffect(() => {
    if (!pack) return;
    document.documentElement.lang = pack.code;
    document.documentElement.dir = pack.dir;
  }, [pack]);

  const choose = (m: AppMode) => { setMode(m); setFellBack(false); setChecks({}); setSttDown(false); };

  if (!caps && apiReachable === false) return <main className="boot-error" lang="en"><p>Cannot reach the Bolo ASHA server. Check your connection and reload.</p></main>;
  if (!caps) return <main className="booting" aria-busy="true" />;
  if (!lang) return <LanguageSelect languages={caps.languages} mode={mode} onChoose={(code, m) => { choose(m); setLang(code); }} />;
  if (!pack) return <main className="booting" aria-busy="true" />;

  const i18n = makeI18n(pack);
  const draft = loadDraft();
  const header = (
    <header className="app-head">
      <h1 className="app-name">{i18n.t("app_name")}</h1>
      <span className="worker" data-testid="worker-name">{demo ? i18n.t("worker_name") : worker?.display_name ?? ""}</span>
      <button className="change-lang" onClick={() => { setLang(null); setPack(null); }}>{i18n.t("change_language")}</button>
    </header>
  );
  return (
    <I18nContext.Provider value={i18n}>
      <div className={`asha-app${demo ? " is-demo" : ""}`} lang={pack.code} dir={pack.dir}>
        {header}
        <ModeBadge caps={caps} fellBack={fellBack} demo={demo} onLeaveDemo={() => choose("live")} />
        <ServiceStatus caps={caps} mic={mic} lang={pack.code} checks={checks} reachable={apiReachable === true} />
        <SyncBadge />
        <main>
          {!workerId ? (
            <WorkerSetup onDone={setWorker} />
          ) : (
            <>
              <VisitFlow key={`${mode}:${pack.code}:${workerId}`} caps={caps} scenario={scenario} workerId={workerId} mode={mode}
                draft={draft && draft.lang === pack.code ? draft : null} onFellBack={setFellBack}
                onSpeechUnavailable={() => setSttDown(true)}
                onMicStatus={setMic}
                onServiceCheck={recordServiceCheck}
                onSaved={() => { setRefresh((n) => n + 1); setUpdated(true); }} />
              <MyVisits workerId={workerId} demo={demo} refresh={refresh} />
              <IncentiveLedger summary={summary} highlight={updated} />
            </>
          )}
        </main>
      </div>
    </I18nContext.Provider>
  );
}
