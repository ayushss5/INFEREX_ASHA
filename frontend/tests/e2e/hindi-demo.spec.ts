import { expect, test, type Page } from "@playwright/test";

const LABEL = "Illustrative sample rates — not official NHM/government rates";
const SCENARIO = {
  visit_main: "आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा। दो बच्चों का measles का टीका बाकी है, नहीं, सिर्फ एक का।",
  answer_age: "सात साल।",
  correct_households: "नहीं, घर तेरह थे।",
  confirm_yes: "हाँ, सही है।",
};

async function money(page: Page, id: string) {
  return Number((await page.getByTestId(id).innerText()).replace(/[^\d]/g, ""));
}

async function runFlow(page: Page, reply: (id: keyof typeof SCENARIO) => Promise<void>) {
  await page.goto("/?demo=1");
  await page.getByRole("button", { name: /हिन्दी/ }).click();
  await expect(page.getByTestId("demo-banner")).toBeVisible();
  await expect(page.getByTestId("incentive-label")).toHaveText(LABEL);
  const earned0 = await money(page, "earned");
  const pending0 = await money(page, "pending");

  await page.getByTestId("start-visit").click();
  await reply("visit_main");
  await expect(page.getByTestId("prompt")).toHaveText("रमेश जी के बेटे की उम्र कितनी है?");
  await expect(page.locator('[data-field="age_years"]')).toHaveAttribute("data-status", "missing");
  await expect(page.locator('[data-entry-type="vaccine_due"] [data-field="count"] .field-value')).toHaveText("1");
  await expect(page.locator('[data-field="households_visited"] .field-value')).toHaveText("12");

  await reply("answer_age");
  await expect(page.getByTestId("prompt")).toContainText("12 घर");
  await expect(page.getByTestId("prompt")).toContainText("PHC");
  await expect(page.locator('[data-field="age_years"]')).toHaveAttribute("data-status", "confirmed");

  await reply("correct_households");
  await expect(page.locator('[data-field="households_visited"] .field-value')).toHaveText("13");
  await expect(page.locator('[data-field="households_visited"] .field-corrected')).toBeVisible();
  await expect(page.getByTestId("prompt")).toContainText("13 घर");

  await reply("confirm_yes");
  await expect(page.getByTestId("saved")).toBeVisible();
  await expect.poll(() => money(page, "earned")).toBe(earned0 + 50);
  await expect.poll(() => money(page, "pending")).toBe(pending0 + 100);

  const visits = await (await page.request.get("/api/visits?worker_id=demo-asha-1")).json();
  const mine = visits.find((v: { visit: { transcript: string[] } }) => v.visit.transcript.includes(SCENARIO.confirm_yes));
  expect(mine.visit.households_visited.value).toBe(13);
  expect(mine.is_complete).toBe(true);
  return mine.visit.id as string;
}

test("Hindi demo flow with scripted clips", async ({ page }) => {
  const visitId = await runFlow(page, async (id) => page.locator(`[data-clip="${id}"]`).click());
  const nav = page.getByTestId("mobile-nav");
  await nav.locator('[data-nav="visits"]').click();
  await page.locator(`[data-visit-id="${visitId}"] button`).click();
  const detail = page.getByTestId("worker-visit-detail");
  await expect(detail.locator('[data-field="households_visited"] .field-value')).toHaveText("13");
  await page.keyboard.press("Escape");
  await nav.locator('[data-nav="home"]').click();
  await expect(page.getByTestId("start-visit")).toBeVisible();
});

test("Hindi flow by typing (audio-independent path)", async ({ page }) => {
  await runFlow(page, async (id) => {
    await page.getByTestId("type-input").fill(SCENARIO[id]);
    await page.getByTestId("type-send").click();
  });
});

test("unclear twice leads to a number picker, and don't-know saves an incomplete record", async ({ page }) => {
  await page.goto("/?demo=1");
  await page.getByRole("button", { name: /हिन्दी/ }).click();
  await page.getByTestId("start-visit").click();
  await page.locator('[data-clip="visit_main"]').click();
  await page.locator('[data-clip="unclear"]').click();
  await expect(page.getByTestId("prompt")).toContainText("माफ़ कीजिए");
  await page.locator('[data-clip="unclear"]').click();
  await expect(page.getByTestId("picker")).toBeVisible();
  await page.getByRole("button", { name: "पता नहीं" }).click();
  await expect(page.getByTestId("prompt")).toContainText("उम्र पता नहीं।");
  await page.locator('[data-clip="confirm_yes"]').click();
  await expect(page.getByTestId("saved")).toBeVisible();
});

test("reloading an unfinished visit returns to language selection", async ({ page }) => {
  await page.goto("/?demo=1");
  const hindi = page.getByRole("button", { name: /हिन्दी/ });
  await hindi.click();
  await page.getByTestId("start-visit").click();
  await page.locator('[data-clip="visit_main"]').click();
  await expect(page.getByTestId("prompt")).toHaveText("रमेश जी के बेटे की उम्र कितनी है?");
  await page.reload();
  await expect(hindi).toBeVisible();
  await hindi.click();
  await expect(page.getByTestId("start-visit")).toBeVisible();
});

test("refresh asks for worker setup again in live mode", async ({ page }) => {
  await page.goto("/");
  const hindi = page.getByRole("button", { name: /हिन्दी/ });
  await hindi.click();
  await page.getByTestId("setup-name").fill("Fictional Worker");
  await page.getByTestId("setup-village").fill("Test Village");
  await page.getByTestId("setup-continue").click();
  await expect(page.getByTestId("start-visit")).toBeVisible();
  await page.reload();
  await expect(hindi).toBeVisible();
  await hindi.click();
  await expect(page.getByTestId("setup-name")).toHaveValue("");
  await expect(page.getByTestId("setup-village")).toHaveValue("");
});
