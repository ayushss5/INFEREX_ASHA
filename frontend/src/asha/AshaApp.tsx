import { useEffect, useState } from "react";
import { getCapabilities, getIncentives, getLanguage, getScenario } from "../lib/api";
import { clearLanguage, getSavedLanguage, loadDraft, saveLanguage } from "../lib/lang";
import { requestPersistentStorage } from "../lib/outbox";
import { startBackgroundSync } from "../lib/sync";
import type { Capabilities, IncentiveSummary, LanguagePackInfo, Scenario } from "../lib/types";
import { I18nContext, makeI18n } from "../shared/i18n";
import { ModeBadge } from "../shared/ModeBadge";
import { SyncBadge } from "../shared/SyncBadge";
import { IncentiveLedger } from "./IncentiveLedger";
import { LanguageSelect } from "./LanguageSelect";
import { VisitFlow } from "./VisitFlow";

// synthetic demo workers (seeded server-side); the Bengali demo belongs to Mitali in Sonarpur
const WORKER_FOR_LANG: Record<string, string> = { hi: "demo-asha-1", bn: "demo-asha-3", en: "demo-asha-1" };

export function AshaApp() {
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [lang, setLang] = useState<string | null>(getSavedLanguage());
  const [pack, setPack] = useState<LanguagePackInfo | null>(null);
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [summary, setSummary] = useState<IncentiveSummary | null>(null);
  const [updated, setUpdated] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [fellBack, setFellBack] = useState(false);

  useEffect(() => {
    getCapabilities().then(setCaps).catch(() => setLoadError(true));
    void requestPersistentStorage();
    startBackgroundSync();
  }, []);
  const WORKER_ID = WORKER_FOR_LANG[lang ?? ""] ?? "demo-asha-1";
  useEffect(() => {
    if (!lang) return;
    getLanguage(lang).then(setPack).catch(() => { clearLanguage(); setLang(null); });
    getScenario(lang).then(setScenario).catch(() => setScenario(null));
    getIncentives(WORKER_ID).then(setSummary).catch(() => setSummary(null));
  }, [lang]);
  useEffect(() => {
    if (!pack) return;
    document.documentElement.lang = pack.code;
    document.documentElement.dir = pack.dir;
  }, [pack]);

  if (loadError) return <main className="boot-error" lang="en"><p>Cannot reach the Bolo ASHA server. Check your connection and reload.</p></main>;
  if (!caps) return <main className="booting" aria-busy="true" />;
  if (!lang) return <LanguageSelect languages={caps.languages} onChoose={(c) => { saveLanguage(c); setLang(c); }} />;
  if (!pack) return <main className="booting" aria-busy="true" />;

  const i18n = makeI18n(pack);
  const draft = loadDraft();
  return (
    <I18nContext.Provider value={i18n}>
      <div className="asha-app" lang={pack.code} dir={pack.dir}>
        <header className="app-head">
          <h1 className="app-name">{i18n.t("app_name")}</h1>
          <span className="worker">{i18n.t("worker_name")}</span>
          <button className="change-lang" onClick={() => { clearLanguage(); setLang(null); setPack(null); }}>{i18n.t("change_language")}</button>
        </header>
        <ModeBadge caps={caps} fellBack={fellBack} />
        <SyncBadge />
        <main>
          <VisitFlow caps={caps} scenario={scenario} workerId={WORKER_ID} draft={draft && draft.lang === pack.code ? draft : null} onFellBack={setFellBack}
            onSaved={() => { getIncentives(WORKER_ID).then((s) => { setSummary(s); setUpdated(true); }); }} />
          <IncentiveLedger summary={summary} highlight={updated} />
        </main>
      </div>
    </I18nContext.Provider>
  );
}
