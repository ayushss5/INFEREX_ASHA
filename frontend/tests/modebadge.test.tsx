import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Capabilities, LanguagePackInfo } from "../src/lib/types";
import { I18nContext, makeI18n } from "../src/shared/i18n";
import { ModeBadge } from "../src/shared/ModeBadge";

const pack = { code: "hi", dir: "ltr", fonts: [], verified: false, choices: {}, prompts: {},
  ui: { live_chip: "लाइव", fell_back: "इस बार नियम-आधारित पहचान इस्तेमाल हुई", demo_banner: "डेमो" } } as LanguagePackInfo;
const live = { mode: "mixed", stt: { provider: "scripted", live: false }, extraction: { provider: "ollama:qwen3:8b", live: true },
  tts: { provider: "prerecorded", live: false }, external_audio: false, languages: [] } as Capabilities;

test("live mode shows a localised notice when a step fell back to rules", () => {
  render(<I18nContext.Provider value={makeI18n(pack)}><ModeBadge caps={live} fellBack /></I18nContext.Provider>);
  expect(screen.getByText("इस बार नियम-आधारित पहचान इस्तेमाल हुई")).toBeTruthy();
});

test("a storage fallback is shown to the worker in her language", () => {
  const p = { ...pack, ui: { ...pack.ui, storage_fallback: "डेटाबेस से जुड़ नहीं पाए" } } as LanguagePackInfo;
  const demo = { ...live, mode: "demo", extraction: { provider: "rules", live: false },
    storage: { backend: "sqlite", provider: "sqlite", fallback: true, detail: "Supabase was unavailable at startup" } } as Capabilities;
  render(<I18nContext.Provider value={makeI18n(p)}><ModeBadge caps={demo} /></I18nContext.Provider>);
  expect(screen.getByText("डेटाबेस से जुड़ नहीं पाए")).toBeTruthy();
});
