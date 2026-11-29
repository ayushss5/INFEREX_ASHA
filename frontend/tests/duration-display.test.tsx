import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import bnPrompts from "../../languages/bn/prompts.json";
import enPrompts from "../../languages/en/prompts.json";
import enUi from "../../languages/en/ui.json";
import hiPrompts from "../../languages/hi/prompts.json";
import hiUi from "../../languages/hi/ui.json";
import { Register } from "../src/asha/Register";
import { durationInEnglish, formatDuration } from "../src/lib/duration";
import type { LanguagePackInfo, Visit, VisitListItem } from "../src/lib/types";
import { I18nContext, makeI18n } from "../src/shared/i18n";
import { VisitDetail } from "../src/supervisor/VisitDetail";

afterEach(cleanup);

// How long someone has been unwell keeps the unit she used (29 Nov 2026): a month is never shown as 30 days.

test.each([
  [3, enPrompts, "3 days"], [1, enPrompts, "1 day"], ["2 months", enPrompts, "2 months"], ["1 month", enPrompts, "1 month"],
  ["1.5 months", enPrompts, "one and a half months"], ["12 hours", enPrompts, "12 hours"],
  ["2 months 3 days", enPrompts, "2 months and 3 days"], ["under 1 day", enPrompts, "since today"],
  [3, hiPrompts, "3 दिन"], ["1.5 months", hiPrompts, "डेढ़ महीने"], ["2.5 years", hiPrompts, "ढाई साल"],
  ["under 1 day", hiPrompts, "आज से"], ["2 months 3 days", bnPrompts, "2 মাস 3 দিন"], ["6 months", bnPrompts, "6 মাস"],
] as const)("%s is shown in the worker's language", (value, prompts, text) => {
  expect(formatDuration(value, prompts as Record<string, string>)).toBe(text);
});

test("a value that is not a duration is left as it is", () => {
  expect(formatDuration("a few days", enPrompts as Record<string, string>)).toBeUndefined();
  expect(formatDuration(null, enPrompts as Record<string, string>)).toBeUndefined();
});

const field = (value: string | number | null, status = value === null ? "missing" : "confirmed") =>
  ({ value, evidence: null, confidence: null, status, source: "clarified" });

function visitWith(duration: string | number, language: string) {
  const sick = {
    id: "e1", type: "sick_referral", person_name: field("Rahul"), relation: field("self"), patient_name: field(null),
    age_years: field(30), vaccine: field(null), count: field(null), symptoms: field("fever"), duration_days: field(duration),
    referred: field("yes"), referred_to: field("PHC"),
  };
  return {
    id: "v1", worker_id: "w", language, village: field("Rampur"), households_visited: field(1), entries: [sick],
    transcript: [], history: [], is_synthetic: false, confirmed_at: "2026-11-29T10:00:00Z",
  } as unknown as Visit;
}

test("the register says how long in her unit, under a label that does not say days", () => {
  const pack = { code: "hi", dir: "ltr", ui: hiUi, prompts: hiPrompts } as unknown as LanguagePackInfo;
  const { container } = render(
    <I18nContext.Provider value={makeI18n(pack)}>
      <Register visit={visitWith("2 months", "hi")} />
    </I18nContext.Provider>,
  );
  const row = container.querySelector('[data-field="duration_days"]');
  expect(row?.textContent).toContain("2 महीने");
  expect(row?.textContent).toContain("कितने समय से");
  expect(row?.textContent).not.toContain("दिन");
});

test("a day count saved before this change still reads as days", () => {
  const pack = { code: "en", dir: "ltr", ui: enUi, prompts: enPrompts } as unknown as LanguagePackInfo;
  const { container } = render(
    <I18nContext.Provider value={makeI18n(pack)}>
      <Register visit={visitWith(3, "en")} />
    </I18nContext.Provider>,
  );
  expect(container.querySelector('[data-field="duration_days"]')?.textContent).toContain("3 days");
});

test("the supervisor sees how long in English with its unit", () => {
  expect(durationInEnglish(3)).toBe("3 days");
  expect(durationInEnglish(1)).toBe("1 day");
  render(<VisitDetail item={{ visit: visitWith("1.5 months", "en"), is_complete: true, worker_name: "w" } as VisitListItem}
                      onClose={() => {}} />);
  expect(screen.getByText("Unwell for").closest("tr")?.textContent).toContain("1.5 months");
});
