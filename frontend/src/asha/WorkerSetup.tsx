import { useState } from "react";
import { registerWorker } from "../lib/api";
import type { Worker } from "../lib/types";
import { useI18n } from "../shared/i18n";

/** Once, before the first real visit: who is recording (her visits are saved under her name). */
export function WorkerSetup({ onDone }: { onDone: (w: Worker) => void }) {
  const { t, pack } = useI18n();
  const [name, setName] = useState("");
  const [village, setVillage] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  return (
    <form className="worker-setup" data-testid="worker-setup" onSubmit={(e) => {
      e.preventDefault();
      if (!name.trim() || busy) return;
      setBusy(true);
      setFailed(false);
      registerWorker(name.trim(), village.trim(), pack.code).then(onDone).catch(() => setFailed(true)).finally(() => setBusy(false));
    }}>
      <h2>{t("setup_title")}</h2>
      <label>
        <span>{t("setup_name")}</span>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} required lang={pack.code} dir={pack.dir}
          autoComplete="name" data-testid="setup-name" />
      </label>
      <label>
        <span>{t("setup_village")}</span>
        <input value={village} onChange={(e) => setVillage(e.target.value)} maxLength={60} lang={pack.code} dir={pack.dir}
          data-testid="setup-village" />
      </label>
      {failed && <p className="setup-error" role="alert">{t("setup_failed")}</p>}
      <button type="submit" disabled={busy || !name.trim()} data-testid="setup-continue">{t("setup_continue")}</button>
    </form>
  );
}
