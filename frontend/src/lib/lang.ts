import type { ConvState } from "./conversation";
import type { AppMode } from "./mode";

const drafts = new Map<AppMode, ConvState>();
let draftMode: AppMode = "live";

export function setDraftMode(mode: AppMode) {
  draftMode = mode;
}

/** Keep separate in-progress drafts while this page is open. */
export function saveDraft(state: ConvState) {
  if (!state.visit || state.phase === "saved" || state.phase === "idle") {
    if (loadDraft()?.lang === state.lang) clearDraft();
    return;
  }
  const { phase, lang, visit, next, expecting, lines } = state;
  drafts.set(draftMode, { phase: phase === "processing" || phase === "error" ? "asking" : phase, lang, visit, next, expecting, lines });
}

export const loadDraft = (): ConvState | null => drafts.get(draftMode) ?? null;
export const clearDraft = () => { drafts.delete(draftMode); };
