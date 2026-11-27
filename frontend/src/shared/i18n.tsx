import { createContext, useContext } from "react";
import type { LanguagePackInfo } from "../lib/types";

export interface I18n {
  pack: LanguagePackInfo;
  t: (key: string, fallback?: string) => string;
}

export const I18nContext = createContext<I18n | null>(null);

export function makeI18n(pack: LanguagePackInfo): I18n {
  return { pack, t: (key, fallback) => pack.ui[key] ?? pack.prompts[key] ?? fallback ?? key };
}

export function useI18n(): I18n {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("I18nContext missing");
  return ctx;
}
