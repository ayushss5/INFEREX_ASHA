import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import enPrompts from "../../languages/en/prompts.json";
import enUi from "../../languages/en/ui.json";
import { Register } from "../src/asha/Register";
import type { LanguagePackInfo, Visit, VisitListItem } from "../src/lib/types";
import { I18nContext, makeI18n } from "../src/shared/i18n";
import { VisitDetail } from "../src/supervisor/VisitDetail";

afterEach(cleanup);

const field = (value: string | number | null, status = value === null ? "missing" : "confirmed") =>
  ({ value, evidence: null, confidence: null, status, source: "clarified" });

// "My mother Sita": the patient by her own name and relation, no other named person, referred to the PHC
const mother = {
  id: "e1", type: "sick_referral", person_name: field(null), relation: field("mother"), patient_name: field("Sita"),
  age_years: field(60), vaccine: field(null), count: field(null), symptoms: field("fever"), duration_days: field(3),
  referred: field("yes"), referred_to: field("PHC"),
};
const visit = {
  id: "v1", worker_id: "w", language: "en", village: field("Rampur"), households_visited: field(1), entries: [mother],
  transcript: [], history: [], is_synthetic: false, confirmed_at: "2026-11-29T10:00:00Z",
} as unknown as Visit;

test("the register shows the patient's own name and the referral answer, not an empty household name", () => {
  const pack = { code: "en", dir: "ltr", ui: enUi, prompts: enPrompts } as unknown as LanguagePackInfo;
  const { container } = render(
    <I18nContext.Provider value={makeI18n(pack)}>
      <Register visit={visit} />
    </I18nContext.Provider>,
  );
  const row = (name: string) => container.querySelector(`[data-field="${name}"]`);
  expect(row("patient_name")?.textContent).toContain("Sita");
  expect(row("relation")?.textContent).toContain("mother");
  expect(row("referred")?.textContent).toContain("Yes");
  expect(row("duration_days")?.textContent).toContain("3");
  expect(row("person_name")).toBeNull();   // nothing missing to show: she named the patient, not a household
});

test("the supervisor sees the patient's own name and whether she referred, with no missing name flagged", () => {
  render(<VisitDetail item={{ visit, is_complete: true, worker_name: "w" } as VisitListItem} onClose={() => {}} />);
  expect(screen.getByText("Patient's own name").closest("tr")?.textContent).toContain("Sita");
  expect(screen.getByText("Referred").closest("tr")?.textContent).toContain("Yes");
  expect(screen.queryByText("Name")).toBeNull();
});
