import type { ConvState } from "./conversation";

const LANG_KEY = "bolo.lang";
const DRAFT_KEY = "bolo.draft";

export const getSavedLanguage = (): string | null => localStorage.getItem(LANG_KEY);
export const saveLanguage = (code: string) => localStorage.setItem(LANG_KEY, code);
export const clearLanguage = () => localStorage.removeItem(LANG_KEY);

/** Keep an in-progress visit across reloads (LOCAL_DRAFT). Finished or empty states are not drafts. */
export function saveDraft(state: ConvState) {
  if (!state.visit || state.phase === "saved" || state.phase === "idle") {
    if (loadDraft()?.lang === state.lang) localStorage.removeItem(DRAFT_KEY); // never wipe another language's draft
    return;
  }
  const { phase, lang, visit, next, expecting, lines } = state;
  localStorage.setItem(DRAFT_KEY, JSON.stringify({ phase: phase === "processing" || phase === "error" ? "asking" : phase, lang, visit, next, expecting, lines }));
}

export function loadDraft(): ConvState | null {
  const raw = localStorage.getItem(DRAFT_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as ConvState;
  } catch {
    localStorage.removeItem(DRAFT_KEY);
    return null;
  }
}

export const clearDraft = () => localStorage.removeItem(DRAFT_KEY);
