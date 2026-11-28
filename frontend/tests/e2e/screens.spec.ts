import { test } from "@playwright/test";

// docs/screens, relative to this file (no machine-specific absolute paths)
const defaultOutput = decodeURIComponent(new URL("../../../docs/screens", import.meta.url).pathname);
for (const vp of [{ width: 360, height: 740 }, { width: 412, height: 915 }]) {
  test(`screens ${vp.width}`, async ({ page }) => {
    const out = test.info().config.metadata.screenDir ?? defaultOutput;
    await page.setViewportSize(vp);
    await page.goto("/?demo=1");
    await page.screenshot({ path: `${out}/${vp.width}-1-language.png`, fullPage: true });
    await page.getByRole("button", { name: /हिन्दी/ }).click();
    await page.waitForSelector('[data-testid="start-visit"]');
    await page.screenshot({ path: `${out}/${vp.width}-2-home.png`, fullPage: true });
    await page.getByTestId("start-visit").click();
    await page.locator('[data-clip="visit_main"]').click();
    await page.waitForSelector('[data-field="age_years"]');
    await page.screenshot({ path: `${out}/${vp.width}-3-ask.png`, fullPage: true });
    await page.locator('[data-clip="answer_age"]').click();
    await page.waitForTimeout(300);
    await page.screenshot({ path: `${out}/${vp.width}-4-readback.png`, fullPage: true });
    await page.locator('[data-clip="confirm_yes"]').click();
    await page.waitForSelector('[data-testid="saved"]');
    await page.waitForTimeout(900);
    await page.screenshot({ path: `${out}/${vp.width}-5-saved.png`, fullPage: true });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    if (overflow) throw new Error("horizontal scroll at " + vp.width);
  });
}

test("supervisor screen", async ({ page }) => {
  const out = test.info().config.metadata.screenDir ?? defaultOutput;
  await page.setViewportSize({ width: 1366, height: 860 });
  await page.goto("/supervisor?demo=1");
  await page.locator(".sv-open").first().click();
  await page.waitForSelector('[data-testid="visit-detail"]');
  await page.screenshot({ path: `${out}/supervisor-1366.png` });
});
