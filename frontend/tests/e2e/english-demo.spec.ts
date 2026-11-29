import { expect, test } from "@playwright/test";

test("English demo flow with scripted clips", async ({ page }) => {
  await page.goto("/?demo=1");
  await page.getByRole("button", { name: /English/ }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.getByTestId("start-visit")).toHaveAccessibleName("New visit");
  await expect(page.getByText("Choose a sample line or type your visit report.")).toBeVisible();
  await page.getByTestId("start-visit").click();
  await expect(page.getByTestId("prompt")).toHaveText("Choose a sample line or type your visit report.");
  await page.locator('[data-clip="visit_main"]').click();
  await expect(page.getByTestId("prompt")).toHaveText("How old is Ramesh ji's son?");
  await expect(page.locator('[data-field="village"] .field-value')).toHaveText("Rampur");
  await page.locator('[data-clip="answer_age"]').click();
  await expect(page.getByTestId("prompt")).toContainText("Is everything correct?");
  await page.locator('[data-clip="yes_but"]').click();
  await expect(page.locator('[data-field="age_years"] .field-value')).toHaveText("8");
  await page.locator('[data-clip="confirm_yes"]').click();
  await expect(page.getByTestId("saved")).toBeVisible();
});
