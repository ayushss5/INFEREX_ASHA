import { expect, test } from "@playwright/test";

test("Bengali demo flow with scripted clips", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /বাংলা/ }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "bn");
  await expect(page.getByText("DEMO MODE — scripted speech and rule-based extraction.")).toBeVisible();
  await page.getByTestId("start-visit").click();
  await page.locator('[data-clip="visit_main"]').click();
  await expect(page.getByTestId("prompt")).toHaveText("রহিম ভাই-এর মেয়ের বয়স কত?");
  await expect(page.locator('[data-entry-type="vaccine_due"] [data-field="count"] .field-value')).toHaveText("1");
  await page.locator('[data-clip="answer_age"]').click();
  await expect(page.getByTestId("prompt")).toContainText("সব ঠিক আছে?");
  await page.locator('[data-clip="correct_households"]').click();
  await expect(page.locator('[data-field="households_visited"] .field-value')).toHaveText("13");
  await page.locator('[data-clip="confirm_yes"]').click();
  await expect(page.getByTestId("saved")).toBeVisible();
  await expect(page.getByText("ভিজিট নথিভুক্ত হয়েছে").first()).toBeVisible();
});
