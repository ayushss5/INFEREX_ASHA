import { expect, test, type Page } from "@playwright/test";

test.use({ serviceWorkers: "block" });

const locales = { en: "en-IN", hi: "hi-IN", bn: "bn-IN" };

async function register(page: Page, lang: keyof typeof locales, start = true) {
  await page.goto("/");
  await page.locator(`.lang-button[lang="${lang}"]`).click();
  await page.getByTestId("setup-name").fill(`Fictional Voice Test ${lang}`);
  await page.getByTestId("setup-village").fill("Rampur");
  await page.getByTestId("setup-continue").click();
  if (start) await page.getByTestId("start-visit").click();
}

async function mockSpeech(page: Page, transcript: string, failure: string | null = null, lateFinal = false) {
  await page.addInitScript(({ transcript, failure, lateFinal }) => {
    window.addEventListener("DOMContentLoaded", () => {
      document.documentElement.dataset.browserSpeechCalls = "0";
    });
    class MockRecognition {
      lang = "";
      onstart?: () => void;
      onend?: () => void;
      onresult?: (e: { results: { isFinal: boolean; 0: { transcript: string } }[] }) => void;
      onerror?: (e: { error: string }) => void;
      start() {
        document.documentElement.dataset.browserSpeechCalls = "1";
        document.documentElement.dataset.browserSpeechLocale = this.lang;
        setTimeout(() => {
          if (failure) this.onerror?.({ error: failure });
          else {
            this.onstart?.();
            const finish = () => this.onresult?.({ results: [{ isFinal: true, 0: { transcript } }] });
            if (lateFinal) { this.onend?.(); setTimeout(finish, 100); }
            else finish();
          }
        }, 0);
      }
      // Shipping engines end the session after stop() and after abort().
      stop() { setTimeout(() => this.onend?.(), 0); }
      abort() { setTimeout(() => this.onend?.(), 0); }
    }
    // Exercise both names used by shipping browser engines.
    const key = failure ? "SpeechRecognition" : "webkitSpeechRecognition";
    Object.defineProperty(window, "SpeechRecognition", { configurable: true, value: undefined });
    Object.defineProperty(window, "webkitSpeechRecognition", { configurable: true, value: undefined });
    Object.defineProperty(window, key, { configurable: true, value: MockRecognition });
  }, { transcript, failure, lateFinal });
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
  await expect(page.getByText(/if your device offers dictation/i)).toBeVisible();
  await expect(page.getByTestId("type-input")).toBeEnabled();
});

test("a final browser transcript survives capture ending first", async ({ page }) => {
  const transcript = "I visited six houses in Rampur.";
  await mockSpeech(page, transcript, null, true);
  await register(page, "en");
  await page.getByRole("button", { name: /I agree/ }).click();
  await expect(page.getByTestId("heard-text")).toHaveValue(transcript);
  await expect(page.getByTestId("heard-send")).toBeEnabled();
});

test("Docker shows optional native services and uses only a matching local voice", async ({ page }) => {
  await page.addInitScript(() => {
    class Utterance {
      voice?: { name: string };
      onend?: () => void;
      constructor(readonly text: string) {}
    }
    const synthesis = new EventTarget();
    Object.assign(synthesis, {
      getVoices: () => [{ name: "Network voice", lang: "en-IN", localService: false },
        { name: "Device voice", lang: "en-GB", localService: true }],
      speak: (utterance: Utterance) => {
        document.documentElement.dataset.selectedVoice = utterance.voice?.name;
        setTimeout(() => utterance.onend?.(), 0);
      },
      cancel: () => {},
    });
    Object.defineProperty(window, "speechSynthesis", { configurable: true, value: synthesis });
    Object.defineProperty(window, "SpeechSynthesisUtterance", { configurable: true, value: Utterance });
  });
  await register(page, "en", false);
  const details = page.getByTestId("services");
  if (!(await details.evaluate((el: HTMLDetailsElement) => el.open))) await details.locator("summary").click();
  await expect(details.locator('[data-service="asr"]')).toHaveAttribute("data-level", "optional");
  await expect(details.locator('[data-service="tts"]')).toHaveAttribute("data-level", "optional");
  await expect(details.locator('[data-service="browser-tts"]')).toHaveAttribute("data-level", "ready");
  await page.getByTestId("start-visit").click();
  await page.getByRole("button", { name: "Listen on this device" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-selected-voice", "Device voice");
  await expect(page.getByTestId("device-speech")).toHaveAttribute("data-state", "idle");
});

test("MediaRecorder fallback uploads the existing 16 kHz PCM WAV format", async ({ page, browserName }) => {
  await page.addInitScript(({ useBrowserFakeDevice }) => {
    Object.defineProperty(window, "AudioWorkletNode", { configurable: true, value: undefined });
    const Context = window.AudioContext;
    let captureContext: AudioContext | undefined;
    window.AudioContext = class extends Context {
      constructor(options?: AudioContextOptions) {
        super(options);
        captureContext = this;
      }
    };
    const fetchRequest = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const audio = init?.body instanceof FormData ? init.body.get("audio") : null;
      if (audio instanceof Blob) {
        const buffer = await audio.arrayBuffer();
        const bytes = new Uint8Array(buffer);
        const header = new DataView(buffer);
        const label = (from: number, to: number) => String.fromCharCode(...bytes.subarray(from, to));
        const valid = bytes.length > 44 && label(0, 4) === "RIFF" && label(8, 12) === "WAVE"
          && header.getUint16(22, true) === 1 && header.getUint32(24, true) === 16_000
          && header.getUint16(34, true) === 16 && header.getUint32(40, true) > 4000;
        document.documentElement.dataset.wavChecked = String(valid);
      }
      return fetchRequest(input, init);
    };
    if (useBrowserFakeDevice) return;
    Object.defineProperty(MediaDevices.prototype, "getUserMedia", { configurable: true, value: async () => {
      const context = captureContext;
      if (!context) throw new Error("Recording has not created its AudioContext");
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      const destination = context.createMediaStreamDestination();
      gain.gain.value = 0.35;
      oscillator.connect(gain).connect(destination);
      oscillator.start();
      const track = destination.stream.getAudioTracks()[0];
      const stop = track.stop.bind(track);
      track.stop = () => { stop(); oscillator.disconnect(); };
      return destination.stream;
    } });
  }, { useBrowserFakeDevice: browserName === "firefox" });
  await page.route("**/api/capabilities*", async (route) => {
    const response = await route.fetch();
    const caps = await response.json();
    caps.stt = { provider: "test-asr", live: true, languages: ["en"] };
    caps.services.asr = { ok: true, configured: true, languages: ["en"] };
    await route.fulfill({ response, json: caps });
  });
  await page.route("**/api/transcribe", async (route) => {
    expect(route.request().headers()["content-type"]).toMatch(/^multipart\/form-data/);
    await route.fulfill({ json: { transcript: "Fictional recorder transport test", review: [] } });
  });
  await register(page, "en");
  const mic = page.getByTestId("mic");
  await mic.click();
  await expect(mic).toHaveAccessibleName(/stop/i);
  await page.waitForTimeout(1400);
  await mic.click();
  await expect(page.getByTestId("heard-text")).toHaveValue("Fictional recorder transport test");
  await expect(page.locator("html")).toHaveAttribute("data-wav-checked", "true");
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
