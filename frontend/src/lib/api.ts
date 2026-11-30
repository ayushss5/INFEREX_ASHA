import type { TurnRequest } from "./conversation";
import type {
  Capabilities, Expecting, IncentiveSummary, LanguagePackInfo, Scenario, StepReply, Visit, VisitListItem, Worker,
} from "./types";

export class NetworkError extends Error {
  name = "NetworkError";
  constructor(message: string, public isTimeout = false) {
    super(message);
  }
}

export class ServerError extends Error {
  name = "ServerError";
  constructor(public status: number, message: string) {
    super(message);
  }
}

const TIMEOUT_MS = 20_000;
// a turn may run live Gemma extraction (backend limit GEMMA_TIMEOUT_S, default 30 s) and then fall back to rules
const TURN_TIMEOUT_MS = 45_000;

export async function request<T>(url: string, init: RequestInit = {}, timeoutMs = TIMEOUT_MS): Promise<T> {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  let res: Response;
  try {
    res = await fetch(url, { ...init, signal: controller.signal });
  } catch (e) {
    const isTimeout = timedOut || (e instanceof DOMException && e.name === "AbortError");
    throw new NetworkError(isTimeout ? "request timed out" : e instanceof Error ? e.message : "network error", isTimeout);
  } finally {
    clearTimeout(timer);
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ServerError(res.status, typeof body.detail === "string" ? body.detail : `HTTP ${res.status}`);
  return body as T;
}

const json = (method: string, body: unknown): RequestInit => ({
  method, headers: { "content-type": "application/json" }, body: JSON.stringify(body),
});

export const getCapabilities = (liveCheck = false) => liveCheck
  ? request<Capabilities>("/api/capabilities?service_check=1", { cache: "no-store" })
  : request<Capabilities>("/api/capabilities");
export const getLanguage = (code: string) => request<LanguagePackInfo>(`/api/languages/${code}`);
export const getScenario = (lang: string) => request<Scenario>(`/api/demo/${lang}/scenario`);
export const prepareSpeech = (lang: string, text: string) =>
  request<{ audio_url: string | null }>("/api/speech/prepare", json("POST", { lang, text }));

export function sendTurn(lang: string, workerId: string, req: TurnRequest, visit?: Visit, expecting?: Expecting,
  demo = false, cloudConsent = false) {
  const { kind, ...rest } = req; // rest keeps `source`: the server stores how each utterance was given
  const mode = demo ? { demo: true } : cloudConsent ? { cloud_consent: true } : {};
  if (kind === "start") return request<StepReply>("/api/visit/start", json("POST", { lang, worker_id: workerId, ...rest, ...mode }), TURN_TIMEOUT_MS);
  return request<StepReply>("/api/visit/turn", json("POST", { lang, worker_id: workerId, visit, expecting, ...rest, ...mode }), TURN_TIMEOUT_MS);
}

export async function transcribe(lang: string, wav: Blob): Promise<{ transcript: string; review?: string[] }> {
  const form = new FormData();
  form.append("lang", lang);
  form.append("audio", wav, "visit.wav");
  return request<{ transcript: string; review?: string[] }>("/api/transcribe", { method: "POST", body: form }, 60_000);
}

export const putVisit = (visit: Visit) =>
  request<{ visit: Visit; created: boolean; is_complete: boolean }>(`/api/visits/${visit.id}`, json("PUT", visit));

export function listVisits(filters: Record<string, string | undefined> = {}) {
  const q = new URLSearchParams(Object.entries(filters).filter(([, v]) => v) as [string, string][]);
  return request<VisitListItem[]>(`/api/visits?${q}`);
}
export const csvUrl = (filters: Record<string, string | undefined> = {}) =>
  `/api/visits.csv?${new URLSearchParams(Object.entries(filters).filter(([, v]) => v) as [string, string][])}`;
export const listWorkers = (includeDemo = true) => request<Worker[]>(`/api/workers${includeDemo ? "" : "?include_demo=false"}`);
/** One worker by id (the worker app's own registration check; the full list is supervisor-only). */
export const getWorkerById = (id: string) => request<Worker>(`/api/workers/${encodeURIComponent(id)}`);
export const registerWorker = (display_name: string, village: string, language: string) =>
  request<Worker>("/api/workers", json("POST", { display_name, village, language }));
export const getIncentives = (workerId: string) => request<IncentiveSummary>(`/api/incentives?worker_id=${encodeURIComponent(workerId)}`);
