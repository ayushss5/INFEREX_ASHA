import { expect, test } from "@playwright/test";

test.describe("outbox with an interrupted save request", () => {
  test.use({ serviceWorkers: "block" });
  test("a visit saved while the network is down queues locally and syncs exactly once", async ({ page, context }) => {
    await page.goto("/?demo=1");
    await page.getByRole("button", { name: /हिन्दी/ }).click();
    await page.getByTestId("start-visit").click();
    await page.locator('[data-clip="visit_main"]').click();
    await page.locator('[data-clip="answer_age"]').click();
    await expect(page.getByTestId("prompt")).toContainText("क्या सब सही है?");

    await page.route("**/api/visits/*", (route) => route.request().method() === "PUT" ? route.abort("internetdisconnected") : route.continue());
    await page.locator('[data-clip="confirm_yes"]').click();
    await expect(page.getByTestId("saved")).toBeVisible();
    await expect(page.getByTestId("sync-badge")).toContainText("भेजना बाकी: 1");

    await page.unroute("**/api/visits/*");
    await context.setOffline(true);
    await context.setOffline(false); // fires the 'online' event → background sync
    await expect(page.getByTestId("sync-badge")).toHaveCount(0, { timeout: 10_000 });

    const visits = await (await page.request.get("/api/visits?worker_id=demo-asha-1")).json();
    const ids = visits.map((v: { visit: { id: string } }) => v.visit.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

test("the app shell opens offline after one online visit", async ({ page, context }) => {
  await page.goto("/?demo=1");
  await page.getByRole("button", { name: /हिन्दी/ }).click();
  await page.waitForSelector('[data-testid="start-visit"]');
  await page.evaluate(async () => { await navigator.serviceWorker.ready; });
  await page.reload(); // let the SW control the page and cache data responses
  await page.getByRole("button", { name: /हिन्दी/ }).click();
  await page.waitForSelector('[data-testid="start-visit"]');
  await context.setOffline(true);
  await page.reload();
  await page.getByRole("button", { name: /हिन्दी/ }).click();
  await expect(page.getByTestId("start-visit")).toBeVisible();
  await expect(page.getByText("बोलो आशा")).toBeVisible();
  await expect(page.locator('[data-service="api"]')).toHaveAttribute("data-level", "down");
  // voice turns need the server: the app says so instead of pretending
  await page.getByTestId("start-visit").click();
  await page.locator('[data-clip="visit_main"]').click();
  await expect(page.getByTestId("prompt")).toHaveText("इंटरनेट नहीं मिल रहा। दोबारा कोशिश कीजिए।");
  await context.setOffline(false);
});
