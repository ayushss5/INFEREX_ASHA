import { CheckCircleIcon } from "../components/Icons";
import type { MicStatus } from "../lib/audio/mic";
import type { Capabilities, ServiceState } from "../lib/types";
import { uiCopy } from "../shared/copy";
import { browserRecognitionFor } from "./BrowserSpeech";
import { useLocalVoice } from "../lib/audio/browserVoice";

type Level = "ok" | "ready" | "partial" | "down" | "optional";
interface Row { key: string; short: string; label: string; level: Level; note: string; lang?: string }
export type ServiceChecks = Partial<Record<"asr" | "gemma" | "tts" | "browserAsr" | "browserTts", "passed" | "failed">>;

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
const ICON: Record<Level, string> = { ok: "✓", ready: "○", partial: "!", down: "✕", optional: "–" };
const LEVEL_LABEL: Record<Level, string> = { ok: "Verified", ready: "Ready to test", partial: "Needs attention", down: "Unavailable", optional: "Optional" };

function speechRow(key: "asr" | "tts", short: string, label: string, s: ServiceState | undefined, lang: string,
  result: ServiceChecks["asr"]): Row {
  if (s?.configured === false) return { key, short, label, level: "optional", note: "Optional server service is not configured" };
  if (!s?.ok) return { key, short, label, level: "down", note: s?.detail ?? "not available" };
  const langs = s.languages ?? [];
  if (!langs.includes(lang)) return { key, short, label, level: "partial", note: `${NAMES[lang] ?? lang} is unsupported` };
  const what = [s.provider, s.model].filter(Boolean).join(" · ");
  const observed = key === "asr" ? "Last recording transcribed" : "Last audio played in this browser";
  const failure = key === "asr" ? "Last transcription request failed" : "Last speech output failed";
  const note = result === "passed" ? observed : result === "failed" ? failure : "Service reports ready";
  return { key, short, label, level: result === "passed" ? "ok" : result === "failed" ? "partial" : "ready",
    note: `${note}${what ? ` (${what})` : ""}` };
}

export function serviceRows(caps: Capabilities, mic: MicStatus | null, lang: string, checks: ServiceChecks = {}, reachable = true,
  localVoice = false): Row[] {
  const s = caps.services;
  if (!s) return [];
  const db = s.database;
  const apiUp = reachable && s.api.ok;
  const cloud = caps.extraction.cloud;
  const browserInput = Boolean(browserRecognitionFor(lang));
  const browserBlocked = mic?.problem === "denied" || mic?.problem === "no_device" || mic?.problem === "busy";
  const microphone: Row = { key: "mic", short: "Mic", label: "Microphone (this browser)",
    level: !mic ? "ready" : !mic.ok ? "down" : mic.permission === "granted" ? "ok" : "ready",
    note: !mic ? "Checking browser support" : !mic.ok ? MIC_NOTE[mic.problem ?? "failed"]
      : mic.permission === "granted" ? "Permission granted" : "Tap the microphone and grant permission if asked" };
  const rows: Row[] = [
    { key: "api", short: "Server", label: "Bolo ASHA server", level: apiUp ? "ok" : "down",
      note: apiUp ? "Reachable" : s.api.detail ?? "The last server check failed" },
    microphone,
    lang === "en" && s.asr.english
      ? speechRow("asr", "Speech in", "English speech recognition", {
        ok: s.asr.english.loaded && s.asr.ok, languages: ["en"], model: s.asr.english.model,
        detail: s.asr.english.detail ?? s.asr.detail,
      }, lang, checks.asr)
      : speechRow("asr", "Speech in", "Speech recognition (AI4Bharat IndicConformer)", s.asr, lang, checks.asr),
    ...(!s.asr.ok || !s.asr.languages?.includes(lang) || checks.asr === "failed" ? [{ key: "browser-asr", short: "Browser voice",
      label: "Browser speech recognition", level: browserBlocked || !browserInput || checks.browserAsr === "failed" ? "partial"
        : checks.browserAsr === "passed" ? "ok" : "ready",
      note: browserBlocked ? "The browser reported a microphone problem"
        : !browserInput ? "Unavailable in this browser or context. Try device dictation if installed."
        : checks.browserAsr === "failed" ? "Last browser attempt failed. See the message beside the voice control."
        : checks.browserAsr === "passed" ? "Last recording produced a transcript"
        : "Browser API detected. Microphone, language and speech service will be checked when used." } satisfies Row] : []),
    ...(!cloud ? [{ key: "ollama", short: "Ollama", label: "Ollama", level: s.ollama.ok ? "ok" : "down",
      note: s.ollama.ok ? `reachable at ${s.ollama.url}` : s.ollama.detail ?? "not reachable" } satisfies Row] : []),
    cloud ? { key: "gemma", short: "Gemma", label: "Cloud Gemma 4", lang,
      level: cloud === "available" ? "ok" : cloud === "unavailable" || cloud === "configuration" ? "down" : "ready",
      note: [uiCopy(lang, `cloud_${cloud}`), s.gemma.detail].filter(Boolean).join(" ") }
    : { key: "gemma", short: "Gemma", label: "Gemma 4 model",
      level: !s.gemma.ok ? "down" : checks.gemma === "failed" ? "partial" : checks.gemma === "passed" ? "ok" : "ready",
      note: !s.gemma.ok ? s.gemma.detail ?? "not available"
        : checks.gemma === "passed" ? `${s.gemma.model} returned valid structured output`
        : checks.gemma === "failed" ? "Last extraction did not return valid Gemma output"
        : `${s.gemma.model} installed${s.gemma.loaded ? " and loaded" : " (loads on first use)"}` },
    speechRow("tts", "Speech out", "Speech output (AI4Bharat TTS)", s.tts, lang, checks.tts),
    ...(!s.tts.ok || !s.tts.languages?.includes(lang) || checks.tts === "failed" ? [{ key: "browser-tts", short: "Device voice",
      label: "On-device speech output", level: !localVoice ? "optional" : checks.browserTts === "failed" ? "partial"
        : checks.browserTts === "passed" ? "ok" : "ready",
      note: !localVoice ? "No matching local voice reported. Read-back is available as text."
        : checks.browserTts === "failed" ? "Last on-device playback failed"
        : checks.browserTts === "passed" ? "The device reported that playback completed"
        : "A matching local voice is selectable. Test it with Listen." } satisfies Row] : []),
    { key: "db", short: "Database", label: "Database", level: !db.ok ? "down" : db.fallback ? "partial" : "ok",
      note: !db.ok ? db.detail ?? "not answering" : `${db.provider}${db.fallback ? ` — fallback: ${db.detail ?? ""}` : ""}` },
  ];
  return apiUp ? rows : rows.map((r) => r.key === "api" || r.key === "mic" || r.key.startsWith("browser-") || r.level === "optional" ? r
    : { ...r, lang: undefined, level: "partial", note: "Could not check while the server is unreachable" });
}

/** Compact, honest service health indicator that expands into full technical diagnostics on request. */
export function ServiceStatus({ caps, mic, lang, checks, reachable, defaultOpen = false }: {
  caps: Capabilities; mic: MicStatus | null; lang: string; checks?: ServiceChecks; reachable?: boolean; defaultOpen?: boolean;
}) {
  const localVoice = useLocalVoice(lang);
  const rows = serviceRows(caps, mic, lang, checks, reachable, Boolean(localVoice));
  if (!rows.length) return null;
  const apiDown = rows.some((r) => r.key === "api" && r.level === "down");
  const problems = rows.filter((r) => r.level === "down" || r.level === "partial").length;
  const tone: Level = apiDown ? "down" : problems ? "partial" : rows.some((r) => r.level === "ready") ? "ready" : "ok";
  const summary = apiDown
    ? "Server unreachable (offline)"
    : problems
      ? `${problems} service ${problems === 1 ? "check needs" : "checks need"} attention`
      : rows.some((r) => r.level === "ready")
        ? "Services ready"
        : rows.some((r) => r.level === "optional") ? "Configured checks passed" : "All service checks passed";

  return (
    <details className={`services services-${tone}`} lang="en" data-testid="services" open={defaultOpen || undefined}>
      <summary className="services-summary">
        {tone === "ok" || tone === "ready" ? (
          <CheckCircleIcon size={16} className={`svc-icon svc-icon-${tone}`} />
        ) : (
          <span className={`svc-dot svc-dot-${tone}`} aria-hidden="true" />
        )}
        <span className="services-title">{summary}</span>
        <span className="services-expand-hint">Details</span>
      </summary>
      <div className="services-body">
        <div className="svc-chips" aria-label="Service status summary">
          {rows.map((r) => (
            <span key={r.key} className={`svc svc-${r.level}`} data-service={r.key} data-level={r.level} title={r.note}>
              <span aria-hidden="true">{ICON[r.level]}</span> {r.short}
            </span>
          ))}
        </div>
        <dl>
          {rows.map((r) => (
            <div key={r.key} className={`svc-row svc-${r.level}`}>
              <dt>{r.label}</dt>
              <dd><span className="sr-only">{LEVEL_LABEL[r.level]}. </span><span lang={r.lang}>{r.note}</span></dd>
            </div>
          ))}
        </dl>
      </div>
    </details>
  );
}
