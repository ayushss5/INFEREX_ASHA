import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

async function scan(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  const serious = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  if (violations.length) console.log("AXE", violations.map((v) => `${v.impact} ${v.id} ${v.nodes.length}`).join(" | "));
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

test("language, home, question, picker and saved screens have no serious axe violations", async ({ page }) => {
  await page.goto("/?demo=1");
  await scan(page);
  await page.getByRole("button", { name: /हिन्दी/ }).click();
  await page.waitForSelector('[data-testid="start-visit"]');
  await scan(page);
  await page.getByTestId("start-visit").click();
  await page.locator('[data-clip="visit_main"]').click();
  await page.waitForSelector('[data-field="age_years"]');
  await scan(page);
  await page.locator('[data-clip="unclear"]').click();
  await page.locator('[data-clip="unclear"]').click();
  await page.waitForSelector('[data-testid="picker"]');
  await scan(page);
  await page.getByRole("button", { name: "7" }).click();
  await page.getByRole("button", { name: "ठीक है" }).click();
  await page.locator('[data-clip="confirm_yes"]').click();
  await page.waitForSelector('[data-testid="saved"]');
  await scan(page);
});

test("keyboard alone completes the typed flow", async ({ page }) => {
  await page.goto("/?demo=1");
  await page.getByRole("button", { name: /हिन्दी/ }).focus();
  await page.keyboard.press("Enter");
  await page.getByTestId("start-visit").focus();
  await page.keyboard.press("Enter");
  await page.getByTestId("type-input").focus();
  await page.keyboard.type("आज रामपुर में बारह घर गई।");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("prompt")).toContainText("क्या सब सही है?");
});

test("reflows at 320px and 200% text without horizontal scroll", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await page.goto("/?demo=1");
  await page.getByRole("button", { name: /हिन्दी/ }).click();
  await page.getByTestId("start-visit").click();
  await page.locator('[data-clip="visit_main"]').click();
  await page.addStyleTag({ content: "html { font-size: 200% !important; }" });
  await page.waitForTimeout(200);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});
