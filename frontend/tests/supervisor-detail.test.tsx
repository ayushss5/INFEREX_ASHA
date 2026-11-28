import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import type { Entry, Visit, VisitListItem } from "../src/lib/types";
import { VisitDetail } from "../src/supervisor/VisitDetail";

afterEach(cleanup);

const field = (value: string | number | null, status = "confirmed") => ({ value, evidence: null, confidence: null, status, source: "extracted" });

test("an unresolved relation is shown to the supervisor, not hidden", () => {
  const sick = { id: "e1", type: "sick_referral", person_name: field("রহিম ভাইজ"), relation: field(null, "missing"),
    age_years: field(7), vaccine: field(null, "missing"), count: field(null, "missing"), symptoms: field("জ্বর"),
    duration_days: field(3), referred_to: field("PHC") };
  const item = { worker_name: "Mitali (Demo)", is_complete: false, visit: { id: "v", worker_id: "demo-asha-3", language: "bn",
    village: field("সোনারপুর"), households_visited: field(12), entries: [sick], transcript: [], history: [], is_synthetic: true,
    confirmed_at: "2026-11-28T01:00:00Z" } } as unknown as VisitListItem;
  render(<VisitDetail item={item} onClose={() => {}} />);
  const row = screen.getByText("Relation").closest("tr")!;
  expect(row.querySelector("[data-status]")?.getAttribute("data-status")).toBe("missing");
});

test("a visit saved before programme visits existed (no programme fields) still opens", () => {
  const blank = { value: null, evidence: null, confidence: null, status: "missing", source: "extracted" } as const;
  const old = { id: "e1", type: "sick_referral", person_name: { ...blank, value: "रमेश", status: "confirmed" }, relation: blank, age_years: blank,
    vaccine: blank, count: blank, symptoms: blank, duration_days: blank, referred_to: blank } as unknown as Entry;
  const visit = { id: "old", worker_id: "w", language: "hi", village: blank, households_visited: blank, entries: [old], transcript: [],
    history: [], is_synthetic: false, confirmed_at: "2026-11-27T10:00:00Z" } as unknown as Visit;
  render(<VisitDetail item={{ visit, is_complete: false, worker_name: "w" }} onClose={() => {}} />);
  expect(screen.getByText("रमेश")).toBeTruthy();
});
