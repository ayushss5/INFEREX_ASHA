import { expect, test, type Page } from "@playwright/test";

const locales = { en: "en-IN", hi: "hi-IN", bn: "bn-IN" };

async function register(page: Page, lang: keyof typeof locales) {
  await page.goto("/");
  await page.locator(`.lang-button[lang="${lang}"]`).click();
  await page.getByTestId("setup-name").fill(`Fictional Voice Test ${lang}`);
  await page.getByTestId("setup-village").fill("Rampur");
  await page.getByTestId("setup-continue").click();
  await page.getByTestId("start-visit").click();
}

async function mockSpeech(page: Page, transcript: string, failure: string | null = null) {
  await page.addInitScript(({ transcript, failure }) => {
    window.addEventListener("DOMContentLoaded", () => {
      document.documentElement.dataset.browserSpeechCalls = "0";
    });
    class MockRecognition {
      lang = "";
      onstart?: () => void;
      onresult?: (e: { results: { isFinal: boolean; 0: { transcript: string } }[] }) => void;
      onerror?: (e: { error: string }) => void;
      start() {
        document.documentElement.dataset.browserSpeechCalls = "1";
        document.documentElement.dataset.browserSpeechLocale = this.lang;
        setTimeout(() => {
          if (failure) this.onerror?.({ error: failure });
          else {
            this.onstart?.();
            this.onresult?.({ results: [{ isFinal: true, 0: { transcript } }] });
          }
        }, 0);
      }
      stop() {}
      abort() {}
    }
    // Exercise both names used by shipping browser engines.
    const key = failure ? "SpeechRecognition" : "webkitSpeechRecognition";
    Object.defineProperty(window, "SpeechRecognition", { configurable: true, value: undefined });
    Object.defineProperty(window, "webkitSpeechRecognition", { configurable: true, value: undefined });
    Object.defineProperty(window, key, { configurable: true, value: MockRecognition });
  }, { transcript, failure });
}

for (const [lang, locale] of Object.entries(locales) as [keyof typeof locales, string][]) {
  test(`consented browser result enters transcript review in ${lang}`, async ({ page }) => {
    const scenario = await (await page.request.get(`/api/demo/${lang}/scenario`)).json();
    const transcript = scenario.steps.find((s: { id: string }) => s.id === "visit_main").transcript;
    await mockSpeech(page, transcript);
    await register(page, lang);
    const consent = page.locator("button[aria-describedby]").filter({
      hasText: /I agree|मैं सहमत|আমি সম্মত/,
    });
    await expect(consent).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("data-browser-speech-calls", "0");
    const requests: string[] = [];
    page.on("request", (r) => { if (r.method() === "POST") requests.push(new URL(r.url()).pathname); });
    await consent.click();
    await expect(page.locator("html")).toHaveAttribute("data-browser-speech-locale", locale);
    await expect(page.getByTestId("heard-text")).toHaveValue(transcript);
    expect(requests).toEqual([]);

    const first = page.waitForResponse((r) => r.url().endsWith("/api/visit/start") && r.ok());
    await page.getByTestId("heard-send").click();
    const step = await (await first).json();
    expect(step.source).toBe("live");
    expect(step.provider.extraction).toBe("rules");
    expect(requests).toEqual(["/api/visit/start"]);
    if (lang !== "en") return;

    const say = async (text: string) => {
      await page.getByTestId("type-input").fill(text);
      await page.getByTestId("type-send").click();
    };
    const draft = await page.request.put(`/api/visits/${step.visit.id}`, { data: step.visit });
    expect(draft.status()).toBe(422);
    await say("Seven years.");
    await expect(page.getByTestId("prompt")).toContainText("Is everything correct?");
    await say("Yes, but the age is eight.");
    await expect(page.locator('[data-field="age_years"] .field-value')).toHaveText("8");
    await say("Yes, it is correct.");
    await expect(page.getByTestId("saved")).toBeVisible();
    const rows = await (await page.request.get(`/api/visits?worker_id=${step.visit.worker_id}`)).json();
    expect(rows).toHaveLength(1);
    expect(rows[0].visit.entries[0].age_years.value).toBe(8);
    expect(rows[0].visit.confirmed_at).toBeTruthy();
  });
}

for (const [failure, message] of [
  ["not-allowed", /blocked microphone/],
  ["network", /could not transcribe/],
  ["language-not-supported", /could not recognise speech in this language/],
] as const) {
  test(`browser speech ${failure} leaves typing available`, async ({ page }) => {
    await mockSpeech(page, "", failure);
    await register(page, "en");
    await page.getByRole("button", { name: /I agree/ }).click();
    await expect(page.getByRole("alert").filter({ hasText: message })).toBeVisible();
    await expect(page.getByTestId("type-input")).toBeEnabled();
    await expect(page.getByTestId("heard")).toHaveCount(0);
  });
}

test("a browser without speech recognition keeps typed input", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "SpeechRecognition", { value: undefined });
    Object.defineProperty(window, "webkitSpeechRecognition", { value: undefined });
  });
  await register(page, "en");
  await expect(page.getByRole("button", { name: /I agree/ })).toHaveCount(0);
  await expect(page.getByTestId("type-input")).toBeEnabled();
});

test("configured server speech recognition takes priority", async ({ page }) => {
  await mockSpeech(page, "unused");
  await page.route("**/api/capabilities*", async (route) => {
    const response = await route.fetch();
    const caps = await response.json();
    caps.stt = { provider: "ai4bharat-indicconformer", live: true, languages: ["en"] };
    caps.services.asr = { ok: true, configured: true, provider: "ai4bharat-indicconformer", languages: ["en"] };
    await route.fulfill({ response, json: caps });
  });
  await register(page, "en");
  await expect(page.getByTestId("mic")).toBeVisible();
  await expect(page.getByRole("button", { name: /I agree/ })).toHaveCount(0);
  await expect(page.locator("html")).toHaveAttribute("data-browser-speech-calls", "0");
});
