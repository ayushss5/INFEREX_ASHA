// Mirrors backend/app/schemas.py — snake_case keys over the wire.
export type FieldStatus = "confirmed" | "needs_check" | "missing";
export type FieldSource = "extracted" | "clarified" | "corrected" | "picker" | "seed" | "said_unknown";
export type EntryType = "vaccine_due" | "vaccine_given" | "sick_referral" | "home_visit" | "pregnancy" | "newborn" | "child";
export type Intent = "confirm" | "deny" | "correct" | "answer" | "unclear" | "dont_know";

export interface Field {
  value: string | number | null;
  evidence: string | null;
  confidence: number | null;
  status: FieldStatus;
  source: FieldSource;
}

export const ENTRY_FIELDS = [
  "person_name", "relation", "age_years", "vaccine", "count", "symptoms", "duration_days", "referred_to",
  // programme visits (backend/app/knowledge/programs.json)
  "pregnancy_month", "anc_checkups", "baby_age_days", "delivery_place", "breastfeeding", "child_age_months", "immunization_up_to_date",
  // the patient's own name when they are someone's relative; whether she referred them ("yes" / "no")
  "patient_name", "referred",
] as const;
export type EntryFieldName = (typeof ENTRY_FIELDS)[number];

export type Entry = { id: string; type: EntryType } & Record<EntryFieldName, Field>;

export interface HistoryItem {
  at: string;
  path: string;
  old: string | number | null;
  new: string | number | null;
  source: FieldSource;
}

export interface Visit {
  id: string;
  worker_id: string;
  language: string;
  village: Field;
  households_visited: Field;
  illness_reported?: Field | null;
  entries: Entry[];
  transcript: string[];
  transcript_sources?: (UtteranceSource | null)[]; // one per transcript line, set by the server
  history: HistoryItem[];
  is_synthetic: boolean;
  confirmed_at: string | null;
  confirmation_token?: string | null; // issued by the server with ready_to_save; saving needs it
}

export type NextKind = "ask" | "readback" | "repeat" | "picker" | "ask_correction" | "identity_check" | "ready_to_save";
export interface Next {
  kind: NextKind;
  path: string | null;
  text: string;
  audio_url: string | null;
  picker: "number" | "choice" | "text" | null;
  choices: string[] | null;
  candidate?: string | null;
  readback_token?: string | null;
}

export type Expecting =
  | { kind: "answer"; path: string; attempt: number }
  | { kind: "identity"; path: string; candidate: string }
  | { kind: "confirm"; attempt: number; readback?: string }
  | { kind: "correction"; attempt?: number };

export type UtteranceSource = "scripted" | "typed" | "live" | "picker";

export interface ProviderInfo { extraction: string; fell_back: boolean }

export interface StepReply {
  visit: Visit;
  next: Next;
  intent?: Intent;
  transcript: string | null;
  source: UtteranceSource;
  provider: ProviderInfo;
  inference?: { engine: string; request_sent: boolean; inference_completed: boolean; schema_validation: string; fallback: boolean } | null;
}

export type CloudState = "connecting" | "unverified" | "available" | "unavailable" | "retry_ready" | "configuration";
export interface Capability { provider: string; live: boolean; languages?: string[]; cloud?: CloudState }
/** One service, from a real check on the server (a health call, a model list, a database query). */
export interface ServiceState {
  ok: boolean;
  configured?: boolean;
  detail?: string | null;
  provider?: string | null;
  model?: string | null;
  languages?: string[];
  installed?: boolean;
  loaded?: boolean;
  url?: string | null;
  backend?: string;
  fallback?: boolean;
  english?: { loaded: boolean; provider: string; model: string; detail: string | null };
}
export interface Services { api: ServiceState; database: ServiceState; asr: ServiceState; ollama: ServiceState; gemma: ServiceState; tts: ServiceState }
export interface LanguageInfo { code: string; name_native: string; name_en: string; dir: "ltr" | "rtl"; status: "available" | "planned" }
export interface Capabilities {
  mode: "demo" | "live" | "mixed";
  stt: Capability;
  extraction: Capability;
  tts: Capability;
  external_audio: boolean;
  languages: LanguageInfo[];
  storage?: { backend: "postgres" | "sqlite"; provider: "supabase" | "postgres" | "sqlite"; fallback: boolean; detail: string | null };
  services?: Services;
}

export interface LanguagePackInfo {
  code: string;
  dir: "ltr" | "rtl";
  fonts: string[];
  verified: boolean;
  ui: Record<string, string>;
  prompts: Record<string, string>;
  choices: Record<string, string[]>;
}

export interface ScenarioStep { id: string; transcript: string; audio_url: string | null }
export interface Scenario { synthetic: boolean; steps: ScenarioStep[]; replies: Record<string, string[]> }

export interface IncentiveLine { visit_id: string; entry_id: string; type: string; amount_inr: number }
export interface IncentiveSummary {
  earned_inr: number;
  pending_inr: number;
  completed: IncentiveLine[];
  pending: IncentiveLine[];
  incomplete: { visit_id: string; entry_id: string; reason: string }[];
  label: string;
  currency: string;
}

export interface VisitListItem { visit: Visit; is_complete: boolean; worker_name: string }
export interface Worker { id: string; display_name: string; village: string; language: string; total: number; incomplete: number; is_demo?: boolean }
