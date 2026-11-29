import { expect, test } from "@playwright/test";

test.use({ viewport: { width: 1366, height: 860 }, isMobile: false, hasTouch: false });

async function recordCorrectedVisit(request: import("@playwright/test").APIRequestContext) {
  const body = (b: object) => ({ data: { lang: "hi", worker_id: "demo-asha-2", demo: true, ...b } });
  let r = await (await request.post("/api/visit/start", body({ clip_id: "visit_main" }))).json();
  r = await (await request.post("/api/visit/turn", body({ visit: r.visit, expecting: { kind: "answer", path: r.next.path, attempt: 0 }, clip_id: "answer_age" }))).json();
  const confirm = (next: { readback_token: string }) => ({ kind: "confirm", attempt: 0, readback: next.readback_token });
  r = await (await request.post("/api/visit/turn", body({ visit: r.visit, expecting: confirm(r.next), clip_id: "correct_households" }))).json();
  r = await (await request.post("/api/visit/turn", body({ visit: r.visit, expecting: confirm(r.next), clip_id: "confirm_yes" }))).json();
  expect(r.next.kind).toBe("ready_to_save");
  await request.put(`/api/visits/${r.visit.id}`, { data: r.visit }); // confirmed and stamped by the server, as the app saves it
}

test("supervisor filters, opens a corrected visit and exports CSV", async ({ page }) => {
  await recordCorrectedVisit(page.request);
  await page.goto("/supervisor?demo=1");
  await expect(page.getByTestId("show-demo")).toBeChecked();

  await page.locator('[data-worker="demo-asha-1"]').click();
  const rows = page.locator('[data-testid="visit-table"] tbody tr');
  await expect(rows.first()).toBeVisible();
  for (const name of await rows.locator("td:nth-child(2)").allInnerTexts()) expect(name).toBe("Sunita (Demo)");

  const weekAgo = new Date(Date.now() - 7 * 86_400_000).toISOString().slice(0, 10);
  const before = await rows.count();
  await page.getByTestId("date-from").fill(weekAgo);
  await expect.poll(() => rows.count()).toBeLessThan(before);

  await page.getByRole("button", { name: "All workers" }).click();
  await page.getByTestId("date-from").fill("");
  await page.getByText("Needs attention", { exact: true }).first().click();
  // wait for the filtered table itself; "no complete rows" alone would also be true while it is still loading
  await expect(page.locator('[data-testid="visit-table"] tbody tr[data-complete="false"]').nth(2)).toBeVisible();
  await expect(page.locator('[data-testid="visit-table"] tbody tr[data-complete="true"]')).toHaveCount(0);

  await page.getByText("All", { exact: true }).click();
  await page.locator('[data-worker="demo-asha-2"]').click();
  await page.locator(".sv-open").first().click();
  await expect(page.getByTestId("history")).toContainText("Houses visited: 12 → 13");

  const csv = await (await page.request.get(await page.getByTestId("export").getAttribute("href") ?? "")).text();
  expect(csv.split(/\r?\n/)[0].replace("﻿", "")).toBe(
    "visit_id,worker_id,worker_name,date,language,village,households_visited,entry_type,person_name,relation,age_years,vaccine,count,symptoms,duration_days,referred_to,needs_attention,flagged_fields,is_synthetic,pregnancy_month,anc_checkups,baby_age_days,delivery_place,breastfeeding,child_age_months,immunization_up_to_date,patient_name,referred,duration");   // duration: how long, in her unit (29 Nov)
});
