import { expect, test, type Page } from "@playwright/test";

// Browser speech recognition through simulated engines whose event order follows the engines' own behaviour.
// These are MOCKED recognition events, not physical microphone tests.
//
// Safari ("webkit"): from WebKit's WebSpeechRecognizerTask.mm (main, read 30 Nov 2026):
// - partial results come from didHypothesizeTranscription, only when interimResults is on
//   (the request's shouldReportPartialResults);
// - the final result comes from didFinishRecognition, which the page gets after it calls stop() (endAudio + finish);
//   in non-continuous mode it is dropped when Apple's task has already completed
//   (`!_doMultipleRecognitions && task.state == Completed`);
// - abort() cancels: no final result is ever delivered; end follows.
// Chrome ("chrome"): a final result at the end of each phrase, end after stop().

test.use({ serviceWorkers: "block" });

type Mode = "webkit" | "webkit-final-dropped" | "webkit-slow-final" | "chrome" | "silence" | "error-after-words";

async function engine(page: Page, mode: Mode, partial: string, final: string) {
  await page.addInitScript(({ mode, partial, final }) => {
    const log: string[] = [];
    (window as unknown as { speechLog: string[] }).speechLog = log;
    type Results = { isFinal: boolean; 0: { transcript: string } }[];
    class Engine {
      lang = "";
      continuous = false;
      interimResults = false;
      maxAlternatives = 1;
      onstart?: () => void;
      onend?: () => void;
      onaudiostart?: () => void;
      onresult?: (e: { results: Results; resultIndex: number }) => void;
      onerror?: (e: { error: string; message?: string }) => void;
      private ended = false;
      private timers: ReturnType<typeof setTimeout>[] = [];
      private later(ms: number, fn: () => void) { this.timers.push(setTimeout(() => { if (!this.ended) fn(); }, ms)); }
      private emit(text: string, isFinal: boolean) {
        log.push(isFinal ? "final" : "partial");
        this.onresult?.({ results: [{ isFinal, 0: { transcript: text } }], resultIndex: 0 });
      }
      private end() {
        if (this.ended) return;
        this.ended = true;
        this.timers.forEach(clearTimeout);
        log.push("end");
        this.onend?.();
      }
      start() {
        log.push(`start:${this.lang}:continuous=${this.continuous}:interim=${this.interimResults}`);
        this.later(0, () => { this.onstart?.(); this.onaudiostart?.(); });
        if (mode === "silence") return;
        const partials = this.interimResults || mode === "chrome";
        if (mode === "chrome") {
          this.later(150, () => this.interimResults && this.emit(partial, false));
          this.later(350, () => this.emit(final, true));           // end of the phrase
          return;
        }
        if (partials) {
          this.later(150, () => this.emit(partial.split(" ").slice(0, 2).join(" "), false));
          this.later(300, () => this.emit(partial, false));
        }
        if (mode === "error-after-words") this.later(500, () => {
          log.push("error");
          this.onerror?.({ error: "network" });
          this.later(0, () => this.end());
        });
      }
      stop() {
        log.push("stop");
        if (mode === "chrome" || mode === "silence") { this.later(50, () => this.end()); return; }
        const dropped = mode === "webkit-final-dropped" && !this.continuous;
        const delay = mode === "webkit-slow-final" ? 2600 : 300;      // final after endAudio + finish
        this.later(delay, () => {
          if (!dropped) this.emit(final, true);
          this.end();
        });
      }
      abort() {
        log.push("abort");
        this.later(0, () => this.end());                             // cancelled: never a final result
      }
    }
    Object.defineProperty(window, "SpeechRecognition", { configurable: true, value: undefined });
    Object.defineProperty(window, "webkitSpeechRecognition", { configurable: true, value: Engine });
  }, { mode, partial, final });
}

async function startSpeaking(page: Page) {
  await page.goto("/");
  await page.locator('.lang-button[lang="en"]').click();
  await page.getByTestId("setup-name").fill("Fictional Voice Test");
  await page.getByTestId("setup-village").fill("Newtown");
  await page.getByTestId("setup-continue").click();
  await page.getByTestId("start-visit").click();
  await page.getByRole("button", { name: /I agree/ }).click();
}

const stopButton = (page: Page) => page.getByRole("button", { name: /Stop browser speech/ });

const SAID = "Today I visited three houses in Newtown.";
const PARTIAL = "today I visited three houses in Newtown";

test("Safari: words are shown while she speaks and the final result after the pause is reviewed", async ({ page }) => {
  await engine(page, "webkit", PARTIAL, SAID);
  await startSpeaking(page);
  await expect(page.getByTestId("browser-speech-live")).toHaveText(PARTIAL);        // live feedback
  await expect(page.getByTestId("heard-text")).toHaveValue(SAID);                  // after the automatic stop
  const log = await page.evaluate(() => (window as unknown as { speechLog: string[] }).speechLog);
  expect(log[0]).toBe("start:en-IN:continuous=true:interim=true");
  expect(log).toContain("stop");
  expect(log).not.toContain("abort");                                              // never discarded mid-result
});

test("Safari: when the engine drops the final result, the words heard are kept for review", async ({ page }) => {
  await engine(page, "webkit-final-dropped", PARTIAL, SAID);
  await startSpeaking(page);
  await expect(page.getByTestId("heard-text")).not.toHaveValue("", { timeout: 10_000 });
  // continuous mode receives the final; a recognizer that never finalises still leaves the partial words
  await expect(page.getByTestId("heard-text")).toHaveValue(new RegExp(`^(${SAID}|${PARTIAL})$`.replace(/\./g, "\\.")));
});

test("Safari: a final result arriving 2.6 s after stop is not cut off", async ({ page }) => {
  await engine(page, "webkit-slow-final", PARTIAL, SAID);
  await startSpeaking(page);
  await expect(page.getByTestId("browser-speech-live")).toHaveText(PARTIAL);
  await expect(page.getByTestId("heard-text")).toHaveValue(SAID, { timeout: 10_000 });
});

test("Stop during speech keeps the words and waits for the final result", async ({ page }) => {
  await engine(page, "webkit", PARTIAL, SAID);
  await startSpeaking(page);
  await expect(page.getByTestId("browser-speech-live")).toHaveText(PARTIAL);
  await stopButton(page).click();
  await expect(page.getByTestId("heard-text")).toHaveValue(SAID);
});

test("Safari: Stop, then a final result 2.6 s later, is reviewed (the old code gave up after 2.5 s)", async ({ page }) => {
  await engine(page, "webkit-slow-final", PARTIAL, SAID);
  await startSpeaking(page);
  await stopButton(page).click({ timeout: 3_000 });
  await expect(page.getByTestId("heard-text")).toHaveValue(SAID, { timeout: 10_000 });
});

test("Chrome: the final result of the phrase is reviewed, then sent", async ({ page }) => {
  await engine(page, "chrome", PARTIAL, SAID);
  await startSpeaking(page);
  await expect(page.getByTestId("heard-text")).toHaveValue(SAID);
  const start = page.waitForResponse((r) => r.url().endsWith("/api/visit/start") && r.ok());
  await page.getByTestId("heard-send").click();
  const step = await (await start).json();
  expect(step.source).toBe("live");
  // a count-only household report must ask about illness before any confirmation
  expect(step.next.kind).not.toBe("readback");
});

test("An error after words keeps the words for review", async ({ page }) => {
  await engine(page, "error-after-words", PARTIAL, SAID);
  await startSpeaking(page);
  await expect(page.getByTestId("heard-text")).toHaveValue(PARTIAL);
});

test("Silence ends with a clear message, an event log without words, and a retry", async ({ page }) => {
  await engine(page, "silence", PARTIAL, SAID);
  await startSpeaking(page);
  await expect(page.getByRole("alert").filter({ hasText: /No clear speech/ })).toBeVisible({ timeout: 20_000 });
  const details = page.getByTestId("browser-speech-details");
  await expect(details).toHaveCount(1);
  const text = await details.textContent();
  expect(text).toMatch(/start .*audiostart .*no-words .*stop .*end/);
  expect(text).not.toContain("Newtown");
  await expect(page.getByRole("button", { name: /I agree/ })).toBeEnabled();         // retry
  await expect(page.getByTestId("type-input")).toBeEnabled();
});

test("Bengali keeps its browser speech button wherever the browser offers recognition", async ({ page }) => {
  await engine(page, "webkit", "আজ আমি তিনটে বাড়িতে গেছি", "আজ আমি তিনটে বাড়িতে গেছি।");
  await page.goto("/");
  await page.locator('.lang-button[lang="bn"]').click();
  await page.getByTestId("setup-name").fill("Fictional Voice Test");
  await page.getByTestId("setup-village").fill("Newtown");
  await page.getByTestId("setup-continue").click();
  await page.getByTestId("start-visit").click();
  await page.getByRole("button", { name: /আমি সম্মত/ }).click();
  const log = await page.evaluate(() => (window as unknown as { speechLog: string[] }).speechLog);
  expect(log[0]).toBe("start:bn-IN:continuous=true:interim=true");
  await expect(page.getByTestId("heard-text")).toHaveValue("আজ আমি তিনটে বাড়িতে গেছি।");
});

test("A language the browser cannot recognise is reported, and typing stays available", async ({ page }) => {
  await page.addInitScript(() => {
    class Unsupported {
      lang = ""; continuous = false; interimResults = false;
      onstart?: () => void; onend?: () => void; onerror?: (e: { error: string }) => void;
      start() { setTimeout(() => { this.onerror?.({ error: "language-not-supported" }); this.onend?.(); }, 0); }
      stop() {} abort() {}
    }
    Object.defineProperty(window, "SpeechRecognition", { configurable: true, value: undefined });
    Object.defineProperty(window, "webkitSpeechRecognition", { configurable: true, value: Unsupported });
  });
  await startSpeaking(page);
  await expect(page.getByRole("alert").filter({ hasText: /could not recognise speech in this language/ })).toBeVisible();
  await expect(page.getByTestId("browser-speech-details")).toContainText("error:language-not-supported");
  await expect(page.getByTestId("type-input")).toBeEnabled();
});

// A whole visit by voice: every reply goes through browser speech recognition (simulated engine: partial words, then
// the final result at the end of the phrase, end after stop), is reviewed and sent; the server's questions decide the
// next reply. A count-only report must lead to the illness and referral questions before the read-back.
const VISITS = {
  en: { report: "Today I visited three houses in Newtown.", confirm: "Yes, everything is correct.",
    answers: { illness_reported: "Yes.", person_name: "Rahul.", relation: "Rahul himself.", symptoms: "Fever.",
      duration_days: "Two days.", referred: "Yes.", referred_to: "PHC.", age_years: "Thirty years." } },
  hi: { report: "आज मैंने न्यूटाउन में तीन घर देखे।", confirm: "हाँ, सब सही है।",
    answers: { illness_reported: "हाँ।", person_name: "राहुल।", relation: "राहुल खुद।", symptoms: "बुखार।",
      duration_days: "दो दिन से।", referred: "हाँ।", referred_to: "पी एच सी।", age_years: "तीस साल।" } },
} as const;

for (const [lang, visit] of Object.entries(VISITS) as [keyof typeof VISITS, (typeof VISITS)[keyof typeof VISITS]][]) {
  test(`a complete ${lang} visit by browser voice: report, illness and referral questions, read-back, signed save`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.addInitScript(() => {
      type Results = { isFinal: boolean; 0: { transcript: string } }[];
      class Voice {
        lang = ""; continuous = false; interimResults = false; maxAlternatives = 1;
        onstart?: () => void; onend?: () => void;
        onresult?: (e: { results: Results; resultIndex: number }) => void;
        onerror?: (e: { error: string }) => void;
        private ended = false;
        start() {
          const said = (window as unknown as { nextPhrase: string }).nextPhrase;
          setTimeout(() => this.onstart?.(), 0);
          setTimeout(() => this.onresult?.({ results: [{ isFinal: false, 0: { transcript: said.slice(0, 6) } }], resultIndex: 0 }), 100);
          setTimeout(() => this.onresult?.({ results: [{ isFinal: true, 0: { transcript: said } }], resultIndex: 0 }), 250);
        }
        stop() { setTimeout(() => { if (!this.ended) { this.ended = true; this.onend?.(); } }, 50); }
        abort() { this.stop(); }
      }
      Object.defineProperty(window, "SpeechRecognition", { configurable: true, value: undefined });
      Object.defineProperty(window, "webkitSpeechRecognition", { configurable: true, value: Voice });
    });
    await page.goto("/");
    await page.locator(`.lang-button[lang="${lang}"]`).click();
    await page.getByTestId("setup-name").fill(`Fictional Voice Visit ${lang}`);
    await page.getByTestId("setup-village").fill("Newtown");
    await page.getByTestId("setup-continue").click();
    await page.getByTestId("start-visit").click();

    const speak = async (phrase: string) => {
      await page.evaluate((p) => { (window as unknown as { nextPhrase: string }).nextPhrase = p; }, phrase);
      await page.getByTestId("browser-speech").getByRole("button").first().click();
      await expect(page.getByTestId("heard-text")).toHaveValue(phrase);
      const reply = page.waitForResponse((r) => /\/api\/visit\/(start|turn)$/.test(r.url()) && r.request().method() === "POST");
      await page.getByTestId("heard-send").click();
      const response = await reply;
      expect(response.ok()).toBe(true);
      return (await response.json()) as { next: { kind: string; path?: string }; visit: { worker_id: string } };
    };

    let step = await speak(visit.report);
    const asked: string[] = [];
    for (let turn = 0; step.next.kind !== "readback" && turn < 14; turn++) {
      expect(["ask", "repeat"], JSON.stringify(step.next)).toContain(step.next.kind);
      const field = (step.next.path ?? "").split("/").pop() as keyof typeof visit.answers;
      asked.push(field);
      step = await speak(visit.answers[field]);
    }
    expect(asked[0]).toBe("illness_reported");                 // a count-only report asks whether anyone was sick
    expect(asked).toEqual(expect.arrayContaining(["duration_days", "referred", "referred_to"]));
    expect(step.next.kind).toBe("readback");
    await speak(visit.confirm);
    await expect(page.getByTestId("saved")).toBeVisible();
    const rows = await (await page.request.get(`/api/visits?worker_id=${step.visit.worker_id}`)).json();
    expect(rows).toHaveLength(1);
    const saved = rows[0].visit;
    expect(saved.confirmed_at).toBeTruthy();
    expect(saved.households_visited.value).toBe(3);
    const sick = saved.entries.find((e: { type: string }) => e.type === "sick_referral");
    expect([sick.duration_days.value, sick.referred.value, sick.referred_to.value, sick.age_years.value]).toEqual([2, "yes", "PHC", 30]);
  });
}
