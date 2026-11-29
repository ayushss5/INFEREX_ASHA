import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import bnPrompts from "../../languages/bn/prompts.json";
import bnUi from "../../languages/bn/ui.json";
import enPrompts from "../../languages/en/prompts.json";
import enUi from "../../languages/en/ui.json";
import hiPrompts from "../../languages/hi/prompts.json";
import hiUi from "../../languages/hi/ui.json";
import { Register } from "../src/asha/Register";
import { VisitFlow } from "../src/asha/VisitFlow";
import type { ConvState } from "../src/lib/conversation";
import type { Capabilities, LanguagePackInfo, Visit } from "../src/lib/types";
import { I18nContext, makeI18n } from "../src/shared/i18n";

afterEach(cleanup);

const field = (value: string | number | null, status = value === null ? "missing" : "confirmed") =>
  ({ value, evidence: null, confidence: null, status, source: "clarified" });

const sickEntry = {
  id: "e1",
  type: "sick_referral",
  person_name: field("cr7"),
  relation: field("self"),
  patient_name: field(null),
  age_years: field(20),
  vaccine: field(null),
  count: field(null),
  symptoms: field("sick"),
  duration_days: field("5 months"),
  referred: field("yes"),
  referred_to: field("Calcutta Hospital"),
};

const vaccineEntry = {
  id: "e2",
  type: "vaccine_due",
  person_name: field(null),
  relation: field(null),
  patient_name: field(null),
  age_years: field(null),
  vaccine: field("measles"),
  count: field(1),
  symptoms: field(null),
  duration_days: field(null),
  referred: field(null),
  referred_to: field(null),
};

const caps: Capabilities = {
  mode: "live",
  stt: { provider: "none", live: false, languages: [] },
  extraction: { provider: "rules", live: false },
  tts: { provider: "none", live: false, languages: [] },
  external_audio: false,
  languages: [],
};

const makeVisit = (lang: string, entries = [sickEntry]): Visit => ({
  id: "v-saved",
  worker_id: "w-1",
  language: lang,
  village: field("new town"),
  households_visited: field(1),
  entries,
  transcript: ["Visited new town"],
  history: [],
  is_synthetic: false,
  confirmed_at: "2026-11-29T12:00:00Z",
}) as unknown as Visit;

test.each([
  ["en", enUi, enPrompts, "Illness reported"],
  ["hi", hiUi, hiPrompts, "बताई गई बीमारी"],
  ["bn", bnUi, bnPrompts, "জানানো অসুস্থতা"],
] as const)(
  "removes '%s' illness label from saved summary and register while preserving all fields",
  (code, ui, prompts, illnessLabel) => {
    const pack = { code, dir: "ltr", ui, prompts, choices: {}, fonts: [], verified: true } as unknown as LanguagePackInfo;
    const visit = makeVisit(code);
    const savedDraft: ConvState = {
      phase: "saved",
      lang: code,
      visit,
      lines: [],
    };

    const { container } = render(
      <I18nContext.Provider value={makeI18n(pack)}>
        <VisitFlow
          caps={caps}
          scenario={null}
          workerId="w-1"
          draft={savedDraft}
          onSaved={() => {}}
          onExitHome={() => {}}
        />
      </I18nContext.Provider>,
    );

    // 1. Saved summary badge omits the illness label while retaining village & households
    const summary = container.querySelector(".saved-summary");
    expect(summary).toBeTruthy();
    expect(summary?.textContent).toContain("new town");
    expect(summary?.textContent).toContain("1");
    expect(summary?.textContent).not.toContain(illnessLabel);

    // 2. Register omits the illness heading and redundant numbering while retaining entry type & all medical rows
    const register = container.querySelector(".register");
    expect(register).toBeTruthy();
    expect(register?.querySelector("h3")).toBeNull();
    expect(register?.querySelector(".entry-no")).toBeNull();
    expect(register?.textContent).not.toContain(illnessLabel);

    const entryEl = register?.querySelector('[data-entry-type="sick_referral"]');
    expect(entryEl?.classList.contains("is-headless")).toBe(true);
    expect(screen.getByText("cr7")).toBeTruthy();
    expect(screen.getByText("20")).toBeTruthy();
    expect(screen.getByText("sick")).toBeTruthy();
    expect(screen.getByText("Calcutta Hospital")).toBeTruthy();
  },
);

test("numbers remaining headed entries sequentially without gaps when an illness entry precedes them", () => {
  const pack = { code: "en", dir: "ltr", ui: enUi, prompts: enPrompts, choices: {}, fonts: [], verified: true } as unknown as LanguagePackInfo;
  const visit = makeVisit("en", [sickEntry, vaccineEntry]);

  const { container } = render(
    <I18nContext.Provider value={makeI18n(pack)}>
      <Register visit={visit} />
    </I18nContext.Provider>,
  );

  const headings = container.querySelectorAll(".register-entry h3");
  expect(headings.length).toBe(1);
  expect(headings[0].querySelector(".entry-no")?.textContent).toBe("1");
  expect(headings[0].textContent).toContain("Vaccine due");
  expect(container.textContent).not.toContain("Illness reported");
});
