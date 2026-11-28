// Pure client conversation state machine. The server is stateless; this holds the visit between turns.
import type { Expecting, Next, StepReply, UtteranceSource, Visit } from "./types";

export type Phase = "idle" | "listening" | "processing" | "asking" | "readback" | "picker" | "saving" | "saved" | "error";

export interface TurnRequest {
  kind: "start" | "turn";
  clip_id?: string;
  transcript?: string;
  picker_value?: string | number | null;
  dont_know?: boolean;
  patient_name?: string;
  source?: UtteranceSource;
}

export interface Line { who: "worker" | "app"; text: string; source?: UtteranceSource }

export interface ConvState {
  phase: Phase;
  lang: string;
  visit?: Visit;
  next?: Next;
  expecting?: Expecting;
  lines: Line[];
  lastRequest?: TurnRequest;
  error?: { kind: "network" | "server" | "input"; message: string };
  fellBack?: boolean;
}

export type Action =
  | { type: "START" }
  | { type: "UTTERANCE_SENT"; request: TurnRequest }
  | { type: "SERVER_REPLY"; reply: StepReply }
  | { type: "SAVE" }
  | { type: "SAVED"; visit: Visit }
  | { type: "FAILED"; error: NonNullable<ConvState["error"]> }
  | { type: "RETRY" }
  | { type: "RESET" };

export const initialState = (lang: string): ConvState => ({ phase: "idle", lang, lines: [] });

export function expectingFor(next: Next, prev: Expecting | undefined): Expecting | undefined {
  switch (next.kind) {
    case "ask":
      return { kind: "answer", path: next.path!, attempt: 0 };
    case "identity_check":
      return { kind: "identity", path: next.path!, candidate: next.candidate! };
    case "readback": // the server's token for exactly what was read back goes back with the yes
      return { kind: "confirm", attempt: 0, readback: next.readback_token ?? undefined };
    case "ask_correction":
      return { kind: "correction" };
    case "repeat":
    case "picker":
      if (prev?.kind === "identity" && next.path) return { kind: "answer", path: next.path, attempt: 2 };
      if (!prev) return next.path ? { kind: "answer", path: next.path, attempt: 1 } : { kind: "confirm", attempt: 1 };
      return { ...prev, attempt: ("attempt" in prev ? prev.attempt ?? 0 : 0) + 1 } as Expecting;
    default:
      return prev;
  }
}

const PHASE_FOR: Record<Next["kind"], Phase> = {
  ask: "asking", repeat: "asking", ask_correction: "asking", identity_check: "asking",
  readback: "readback", picker: "picker", ready_to_save: "saving",
};

export function reduce(state: ConvState, action: Action): ConvState {
  switch (action.type) {
    case "START":
      return { ...initialState(state.lang), phase: "listening" };
    case "UTTERANCE_SENT":
      return { ...state, phase: "processing", lastRequest: action.request, error: undefined };
    case "SERVER_REPLY": {
      const { reply } = action;
      const lines = [...state.lines];
      if (reply.transcript) lines.push({ who: "worker", text: reply.transcript, source: reply.source });
      if (reply.next.text) lines.push({ who: "app", text: reply.next.text });
      // stamp confirmation once, here, so a reload mid-save resends the identical payload (idempotent PUT)
      const visit = reply.next.kind === "ready_to_save" && !reply.visit.confirmed_at
        ? { ...reply.visit, confirmed_at: new Date().toISOString() } : reply.visit;
      return {
        ...state, phase: PHASE_FOR[reply.next.kind], visit, next: reply.next,
        expecting: expectingFor(reply.next, state.expecting), lines, fellBack: reply.provider.fell_back, error: undefined,
      };
    }
    case "SAVE":
      return { ...state, phase: "saving" };
    case "SAVED":
      return { ...state, phase: "saved", visit: action.visit };
    case "FAILED":
      return { ...state, phase: "error", error: action.error };
    case "RETRY":
      return { ...state, phase: "processing", error: undefined };
    case "RESET":
      return initialState(state.lang);
  }
}
