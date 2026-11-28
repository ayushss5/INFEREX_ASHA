import type { MicStatus } from "../lib/audio/mic";
import type { Capabilities, ServiceState } from "../lib/types";

type Level = "ok" | "partial" | "down";
interface Row { key: string; short: string; label: string; level: Level; note: string }

const MIC_NOTE: Record<string, string> = {
  insecure: "needs https (or localhost)",
  unsupported: "this browser cannot record audio",
  policy: "this window is not allowed to use the microphone: open the app in Chrome, Edge or Safari",
  denied: "permission refused: allow the microphone for this site in the browser",
  no_device: "no microphone found",
  busy: "in use by another app",
  failed: "could not start",
};
const NAMES: Record<string, string> = { hi: "Hindi", bn: "Bengali", en: "English" };
const ICON: Record<Level, string> = { ok: "✓", partial: "!", down: "✕" };

function speechRow(key: string, short: string, label: string, s: ServiceState | undefined, lang: string): Row {
  if (!s?.ok) return { key, short, label, level: "down", note: s?.detail ?? "not available" };
  const langs = s.languages ?? [];
  const forLang = langs.includes(lang);
  const what = [s.provider, s.model].filter(Boolean).join(" · ");
  return { key, short, label, level: forLang ? "ok" : "partial",
    note: forLang ? `working (${langs.map((l) => NAMES[l] ?? l).join(", ")})${what ? ` — ${what}` : ""}`
      : `working, but not for ${NAMES[lang] ?? lang} (only ${langs.map((l) => NAMES[l] ?? l).join(", ") || "none"})` };
}

export function serviceRows(caps: Capabilities, mic: MicStatus | null, lang: string): Row[] {
  const s = caps.services;
  if (!s) return [];
  const db = s.database;
  return [
    { key: "api", short: "Server", label: "Bolo ASHA server", level: "ok", note: "reachable" },
    { key: "mic", short: "Mic", label: "Microphone (this browser)", level: !mic ? "partial" : mic.ok ? "ok" : "down",
      note: !mic ? "checking…" : mic.ok ? (mic.permission === "granted" ? "allowed" : "the browser will ask for permission") : MIC_NOTE[mic.problem ?? "failed"] },
    speechRow("asr", "Speech in", "Speech recognition (AI4Bharat IndicConformer)", s.asr, lang),
    { key: "ollama", short: "Ollama", label: "Ollama", level: s.ollama.ok ? "ok" : "down",
      note: s.ollama.ok ? `reachable at ${s.ollama.url}` : s.ollama.detail ?? "not reachable" },
    { key: "gemma", short: "Gemma", label: "Gemma 4 model", level: s.gemma.ok ? "ok" : "down",
      note: s.gemma.ok ? `${s.gemma.model} installed${s.gemma.loaded ? " and loaded" : " (loads on first use)"}` : s.gemma.detail ?? "not available" },
    speechRow("tts", "Speech out", "Speech output (AI4Bharat TTS)", s.tts, lang),
    { key: "db", short: "Database", label: "Database", level: !db.ok ? "down" : db.fallback ? "partial" : "ok",
      note: !db.ok ? db.detail ?? "not answering" : `${db.provider}${db.fallback ? ` — fallback: ${db.detail ?? ""}` : ""}` },
  ];
}

/** Which services work right now, from real checks. Technical, so in English; problems the worker must act on are
 * also shown to her in her own language where they happen. */
export function ServiceStatus({ caps, mic, lang }: { caps: Capabilities; mic: MicStatus | null; lang: string }) {
  const rows = serviceRows(caps, mic, lang);
  if (!rows.length) return null;
  const problems = rows.filter((r) => r.level !== "ok").length;
  return (
    <details className="services" lang="en" data-testid="services">
      <summary>
        <span className="services-title">{problems ? `Services: ${problems} need attention` : "Services: all working"}</span>
        <span className="svc-chips">
          {rows.map((r) => (
            <span key={r.key} className={`svc svc-${r.level}`} data-service={r.key} data-level={r.level} title={r.note}>
              <span aria-hidden="true">{ICON[r.level]}</span> {r.short}
            </span>
          ))}
        </span>
      </summary>
      <dl>
        {rows.map((r) => (
          <div key={r.key} className={`svc-row svc-${r.level}`}>
            <dt>{r.label}</dt>
            <dd><span className="sr-only">{r.level === "ok" ? "working: " : r.level === "partial" ? "partly working: " : "not working: "}</span>{r.note}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
