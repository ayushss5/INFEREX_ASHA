import type { TurnRequest } from "./conversation";
import type {
  Capabilities, Expecting, IncentiveSummary, LanguagePackInfo, Scenario, StepReply, Visit, VisitListItem, Worker,
} from "./types";

export class NetworkError extends Error {
  name = "NetworkError";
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
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(url, { ...init, signal: controller.signal });
  } catch (e) {
    throw new NetworkError(e instanceof Error ? e.message : "network error");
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

export const getCapabilities = () => request<Capabilities>("/api/capabilities");
export const getLanguage = (code: string) => request<LanguagePackInfo>(`/api/languages/${code}`);
export const getScenario = (lang: string) => request<Scenario>(`/api/demo/${lang}/scenario`);

export function sendTurn(lang: string, workerId: string, req: TurnRequest, visit?: Visit, expecting?: Expecting) {
  const { kind, source: _source, ...rest } = req;
  if (kind === "start") return request<StepReply>("/api/visit/start", json("POST", { lang, worker_id: workerId, ...rest }), TURN_TIMEOUT_MS);
  return request<StepReply>("/api/visit/turn", json("POST", { lang, worker_id: workerId, visit, expecting, ...rest }), TURN_TIMEOUT_MS);
}

export async function transcribe(lang: string, wav: Blob): Promise<string> {
  const form = new FormData();
  form.append("lang", lang);
  form.append("audio", wav, "visit.wav");
  return (await request<{ transcript: string }>("/api/transcribe", { method: "POST", body: form }, 60_000)).transcript;
}

export const putVisit = (visit: Visit) =>
  request<{ visit: Visit; created: boolean; is_complete: boolean }>(`/api/visits/${visit.id}`, json("PUT", visit));

export function listVisits(filters: Record<string, string | undefined> = {}) {
  const q = new URLSearchParams(Object.entries(filters).filter(([, v]) => v) as [string, string][]);
  return request<VisitListItem[]>(`/api/visits?${q}`);
}
export const csvUrl = (filters: Record<string, string | undefined> = {}) =>
  `/api/visits.csv?${new URLSearchParams(Object.entries(filters).filter(([, v]) => v) as [string, string][])}`;
export const listWorkers = () => request<Worker[]>("/api/workers");
export const getIncentives = (workerId: string) => request<IncentiveSummary>(`/api/incentives?worker_id=${encodeURIComponent(workerId)}`);
