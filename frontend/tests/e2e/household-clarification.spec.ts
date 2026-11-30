import { expect, test } from "@playwright/test";

const reports = {
  en: ["I visited 6 houses in Rampur.", "No", "Actually I visited 7 houses", "Yes"],
  hi: ["आज रामपुर में 6 घर गई।", "नहीं", "नहीं, 7 घर गई", "हाँ"],
  bn: ["আজ রামপুরে 6 বাড়ি গিয়েছি।", "না", "না, বাড়ি 7টা ছিল", "হ্যাঁ"],
};

for (const [lang, [report, no, correction, yes]] of Object.entries(reports)) {
  test(`household visit clarifies illness before confirmation in ${lang}`, async ({ page }) => {
    await page.goto("/");
    await page.locator(`.lang-button[lang="${lang}"]`).click();
    await page.getByTestId("setup-name").fill("Fictional acceptance worker");
    await page.getByTestId("setup-village").fill("Rampur");
    await page.getByTestId("setup-continue").click();
    await page.getByTestId("start-visit").click();
    const say = async (text: string, path: "start" | "turn" = "turn") => {
      const response = page.waitForResponse((r) => r.url().endsWith(`/api/visit/${path}`) && r.ok());
      await page.getByTestId("type-input").fill(text);
      await page.getByTestId("type-send").click();
      return await (await response).json();
    };
    const start = await say(report, "start");
    expect(start.next.path).toBe("illness_reported");
    expect(start.next.readback_token).toBeNull();
    await expect(page.getByTestId("prompt")).toContainText(start.next.text);
    expect((await say(no)).next.kind).toBe("readback");
    const changed = await say(correction);
    expect(changed.visit.households_visited.value).toBe(7);
    expect(changed.next.kind).toBe("readback");
    const confirmed = await say(yes);
    expect(confirmed.next.kind).toBe("ready_to_save");
    await expect(page.getByTestId("saved")).toBeVisible();
    const history = await (await page.request.get(`/api/visits?worker_id=${confirmed.visit.worker_id}`)).json();
    expect(history).toHaveLength(1);
    expect(history[0].visit.illness_reported.value).toBe("no");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  });
}
