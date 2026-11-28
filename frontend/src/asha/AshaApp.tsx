import { useEffect, useState } from "react";
import { getCapabilities, getIncentives, getLanguage, getScenario, listWorkers } from "../lib/api";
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
import { ServiceStatus } from "./ServiceStatus";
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
  const [loadError, setLoadError] = useState(false);
  const [fellBack, setFellBack] = useState(false);
  const [sttDown, setSttDown] = useState(false);
  const demo = mode === "demo";
  setDraftMode(mode);

  useEffect(() => {
    getCapabilities().then(setCaps).catch(() => setLoadError(true));
    void probeMic().then(setMic);
    void requestPersistentStorage();
    startBackgroundSync();
    // service states are re-checked while the app is open, so the panel never shows a stale "working"
    const timer = setInterval(() => { getCapabilities().then(setCaps).catch(() => {}); }, STATUS_POLL_MS);
    return () => clearInterval(timer);
  }, []);
  // speech recognition failed: re-check now (the badge stops saying live) and every 15 s until the server says it is back
  useEffect(() => {
    if (!sttDown) return;
    let stopped = false;
    const check = () => getCapabilities()
      .then((fresh) => { if (stopped) return; setCaps(fresh); if (fresh.stt.live) setSttDown(false); })
      .catch(() => {});
    check();
    const timer = setInterval(check, 15_000);
    return () => { stopped = true; clearInterval(timer); };
  }, [sttDown]);
  // a registered worker the server no longer knows (e.g. a fresh database) registers again
  useEffect(() => {
    if (demo || !worker) return;
    listWorkers(false).then((all) => { if (!all.some((w) => w.id === worker.id)) setWorker(null); }).catch(() => {});
  }, [demo, worker]);

  const workerId = demo ? DEMO_WORKER_FOR_LANG[lang ?? ""] ?? "demo-asha-1" : worker?.id ?? null;
  useEffect(() => {
    if (!lang) return;
    getLanguage(lang).then(setPack).catch(() => setLang(null));
    if (demo) getScenario(lang).then(setScenario).catch(() => setScenario(null));
    else setScenario(null);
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

  const choose = (m: AppMode) => { setMode(m); setFellBack(false); };

  if (loadError) return <main className="boot-error" lang="en"><p>Cannot reach the Bolo ASHA server. Check your connection and reload.</p></main>;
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
        <ServiceStatus caps={caps} mic={mic} lang={pack.code} />
        <SyncBadge />
        <main>
          {!workerId ? (
            <WorkerSetup onDone={setWorker} />
          ) : (
            <>
              <VisitFlow key={`${mode}:${pack.code}:${workerId}`} caps={caps} scenario={scenario} workerId={workerId} mode={mode}
                draft={draft && draft.lang === pack.code ? draft : null} onFellBack={setFellBack}
                onSpeechUnavailable={() => setSttDown(true)}
                onMicProblem={() => void probeMic().then(setMic)}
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
