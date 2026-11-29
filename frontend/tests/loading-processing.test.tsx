import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { AshaApp } from "../src/asha/AshaApp";
import { VisitFlow } from "../src/asha/VisitFlow";
import * as api from "../src/lib/api";
import * as recorder from "../src/lib/audio/recorder";
import type { Capabilities, Field, LanguagePackInfo, Scenario, StepReply, Visit } from "../src/lib/types";
import { I18nContext, makeI18n } from "../src/shared/i18n";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const blank: Field = { value: null, evidence: null, confidence: null, status: "missing", source: "extracted" };

const makePack = (code: "hi" | "bn" | "en"): LanguagePackInfo => ({
  code,
  dir: "ltr",
  fonts: [],
  verified: false,
  choices: {},
  ui: {
    start_visit: "New visit",
    speak: "Speak",
    stop: "Stop",
    type_instead: "Type instead",
    send: "Send",
    choose_clip: "Choose clip",
    scripted_tag: "scripted",
    typed_tag: "typed",
    spoken_tag: "spoken",
    today_register: "Today's register",
    heard_title: "We heard:",
    heard_hint: "Edit if wrong",
    record_again: "Record again",
    retry: "Try again",
    transcript_title: "Transcript",
    "field.village": "Village",
    "field.households_visited": "Houses visited",
    "status.confirmed": "Confirmed",
    "status.needs_check": "Check",
    "status.missing": "Missing",
    recording_silent: "Only silence was recorded.",
    stt_unavailable: "Speech recognition unavailable.",
  },
  prompts: {
    press_to_speak: "Tap Speak to start.",
    too_short: "Recording too short.",
    network_retry: "Connection lost. Please try again.",
  },
});

const liveCaps: Capabilities = {
  mode: "live",
  stt: { provider: "ai4bharat-indicconformer", live: true, languages: ["hi", "bn", "en"] },
  extraction: { provider: "ollama:gemma4:latest", live: true },
  tts: { provider: "ai4bharat-tts", live: false, languages: [] },
  external_audio: false,
  languages: [
    { code: "hi", name_native: "हिन्दी", name_en: "Hindi", dir: "ltr", status: "available" },
    { code: "bn", name_native: "বাংলা", name_en: "Bengali", dir: "ltr", status: "available" },
    { code: "en", name_native: "English", name_en: "English", dir: "ltr", status: "available" },
  ],
};

const sampleVisit = (lang: string): Visit => ({
  id: "v-1",
  worker_id: "w-1",
  language: lang,
  village: { ...blank, value: "Rampur", status: "confirmed" },
  households_visited: { ...blank, value: 12, status: "confirmed" },
  entries: [],
  transcript: ["Visited 12 houses in Rampur"],
  transcript_sources: ["live"],
  history: [],
  is_synthetic: false,
  confirmed_at: null,
});

const speechSamples = () => Float32Array.from({ length: 16000 }, (_, i) => 0.25 * Math.sin((2 * Math.PI * 220 * i) / 16000));

test("startup screen shows 'Preparing your workspace...' for at least the minimum display duration, then transitions automatically", async () => {
  vi.useFakeTimers();
  try {
    let resolveCaps!: (c: Capabilities) => void;
    vi.spyOn(api, "getCapabilities").mockImplementation(() => new Promise((r) => { resolveCaps = r; }));

    render(<MemoryRouter><AshaApp /></MemoryRouter>);
    expect(screen.getByTestId("startup-screen")).toBeTruthy();
    expect(screen.getByText("Preparing your workspace...")).toBeTruthy();

    // Even when capabilities resolve almost immediately, startup screen remains visible briefly to avoid a flash
    await act(async () => { resolveCaps(liveCaps); });
    expect(screen.getByTestId("startup-screen")).toBeTruthy();

    await act(async () => { vi.advanceTimersByTime(860); });
    expect(screen.queryByTestId("startup-screen")).toBeNull();
    expect(screen.getByRole("button", { name: /हिन्दी/ })).toBeTruthy();
  } finally {
    vi.useRealTimers();
  }
});

test("startup screen waits when initialization is slower than minimum duration, then transitions immediately once ready", async () => {
  vi.useFakeTimers();
  try {
    let resolveCaps!: (c: Capabilities) => void;
    vi.spyOn(api, "getCapabilities").mockImplementation(() => new Promise((r) => { resolveCaps = r; }));

    render(<MemoryRouter><AshaApp /></MemoryRouter>);
    await act(async () => { vi.advanceTimersByTime(1000); });
    // Minimum duration elapsed, but capabilities are still pending -> must stay visible
    expect(screen.getByTestId("startup-screen")).toBeTruthy();

    // Once capabilities resolve, transitions immediately with zero extra wait
    await act(async () => { resolveCaps(liveCaps); });
    expect(screen.queryByTestId("startup-screen")).toBeNull();
    expect(screen.getByRole("button", { name: /English/ })).toBeTruthy();
  } finally {
    vi.useRealTimers();
  }
});

test("startup initialization failure displays error state and recovers on retry", async () => {
  vi.useFakeTimers();
  try {
    const spy = vi.spyOn(api, "getCapabilities")
      .mockRejectedValueOnce(new api.NetworkError("offline"))
      .mockRejectedValueOnce(new api.NetworkError("offline"))
      .mockResolvedValue(liveCaps);

    render(<MemoryRouter><AshaApp /></MemoryRouter>);
    await act(async () => { await Promise.resolve(); await Promise.resolve(); });
    expect(screen.getByTestId("startup-error")).toBeTruthy();

    fireEvent.click(screen.getByTestId("startup-retry"));
    await act(async () => { vi.advanceTimersByTime(900); await Promise.resolve(); });
    expect(screen.getByRole("button", { name: /English/ })).toBeTruthy();
    expect(spy.mock.calls.length).toBeGreaterThanOrEqual(3);
  } finally {
    vi.useRealTimers();
  }
});

test("slow transcription shows waveform + transcript skeleton ('Processing your voice...'), then reveals editable transcript", async () => {
  let resolveTranscribe!: (result: { transcript: string; review?: string[] }) => void;
  vi.spyOn(recorder, "startRecording").mockResolvedValue({ stop: async () => speechSamples() });
  vi.spyOn(api, "transcribe").mockImplementation(() => new Promise((r) => { resolveTranscribe = r; }));

  render(
    <I18nContext.Provider value={makeI18n(makePack("en"))}>
      <VisitFlow caps={liveCaps} scenario={null} workerId="w-1" draft={null} onSaved={() => {}} />
    </I18nContext.Provider>,
  );

  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.click(screen.getByTestId("mic"));
  await waitFor(() => expect(screen.getByTestId("mic").getAttribute("aria-pressed")).toBe("true"));
  fireEvent.click(screen.getByTestId("mic"));

  expect(await screen.findByTestId("processing-transcribing")).toBeTruthy();
  expect(screen.getAllByText("Processing your voice...").length).toBeGreaterThan(0);

  await act(async () => { resolveTranscribe({ transcript: "Visited 12 houses in Rampur. NO FAVOR", review: ["NO FAVOR"] }); });
  expect(await screen.findByTestId("heard")).toBeTruthy();
  expect((screen.getByTestId("heard-text") as HTMLTextAreaElement).value).toBe("Visited 12 houses in Rampur. NO FAVOR");
  expect(screen.getByText(/Check this wording before sending.*NO FAVOR/)).toBeTruthy();
  expect(screen.queryByTestId("processing-transcribing")).toBeNull();
});

test("slow extraction shows 'Understanding the information...' with register skeleton, then subsequent turn shows 'Preparing the next question...'", async () => {
  let resolveStart!: (r: StepReply) => void;
  let resolveTurn!: (r: StepReply) => void;
  const turnSpy = vi.spyOn(api, "sendTurn")
    .mockImplementationOnce(() => new Promise((r) => { resolveStart = r; }))
    .mockImplementationOnce(() => new Promise((r) => { resolveTurn = r; }));

  render(
    <I18nContext.Provider value={makeI18n(makePack("en"))}>
      <VisitFlow caps={liveCaps} scenario={null} workerId="w-1" draft={null} onSaved={() => {}} />
    </I18nContext.Provider>,
  );

  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.change(screen.getByTestId("type-input"), { target: { value: "Visited 12 houses in Rampur" } });
  fireEvent.click(screen.getByTestId("type-send"));

  // Understanding state with paper-register skeleton
  expect(await screen.findByTestId("processing-understanding")).toBeTruthy();
  expect(screen.getAllByText("Understanding the information...").length).toBeGreaterThan(0);

  await act(async () => {
    resolveStart({
      visit: sampleVisit("en"),
      next: { kind: "ask", path: "village", text: "Which village?", audio_url: null, picker: null, choices: null },
      transcript: "Visited 12 houses in Rampur",
      source: "typed",
      provider: { extraction: "ollama:gemma4:latest", fell_back: false },
    });
  });

  await waitFor(() => expect(screen.getByTestId("prompt").textContent).toBe("Which village?"));
  expect(screen.queryByTestId("processing-understanding")).toBeNull();

  // Subsequent turn: Preparing the next question while existing Register stays visible
  fireEvent.change(screen.getByTestId("type-input"), { target: { value: "Rampur" } });
  fireEvent.click(screen.getByTestId("type-send"));
  expect(await screen.findByTestId("processing-question")).toBeTruthy();
  expect(screen.getByText("Preparing the next question...")).toBeTruthy();
  expect(screen.getByText("Rampur")).toBeTruthy(); // existing register did not flash away

  await act(async () => {
    resolveTurn({
      visit: sampleVisit("en"),
      next: { kind: "readback", path: null, text: "12 houses in Rampur. Correct?", audio_url: null, picker: null, choices: null },
      transcript: "Rampur",
      source: "typed",
      provider: { extraction: "ollama:gemma4:latest", fell_back: false },
    });
  });

  await waitFor(() => expect(screen.getByTestId("prompt").textContent).toBe("12 houses in Rampur. Correct?"));
  expect(turnSpy).toHaveBeenCalledTimes(2);
});

test("service timeout shows timeout message with retry and typed fallback, never marking visit as saved", async () => {
  vi.spyOn(api, "sendTurn").mockRejectedValue(new api.NetworkError("request timed out", true));

  render(
    <I18nContext.Provider value={makeI18n(makePack("en"))}>
      <VisitFlow caps={liveCaps} scenario={null} workerId="w-1" draft={null} onSaved={() => {}} />
    </I18nContext.Provider>,
  );

  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.change(screen.getByTestId("type-input"), { target: { value: "12 houses" } });
  fireEvent.click(screen.getByTestId("type-send"));

  expect(await screen.findByText(/took longer than expected/i)).toBeTruthy();
  expect(screen.getByRole("button", { name: /Try again/i })).toBeTruthy();
  expect(screen.getByTestId("type-input")).toBeTruthy();
  expect(screen.queryByTestId("saved")).toBeNull();
});

test("duplicate submissions are prevented while a turn is already in flight", async () => {
  let resolveStart!: (r: StepReply) => void;
  const spy = vi.spyOn(api, "sendTurn").mockImplementation(() => new Promise((r) => { resolveStart = r; }));
  const scenario: Scenario = {
    synthetic: true,
    steps: [{ id: "visit_main", transcript: "Demo line", audio_url: null }],
    replies: { start: ["visit_main"] },
  };

  render(
    <I18nContext.Provider value={makeI18n(makePack("en"))}>
      <VisitFlow caps={liveCaps} scenario={scenario} workerId="w-1" draft={null} mode="demo" onSaved={() => {}} />
    </I18nContext.Provider>,
  );

  fireEvent.click(screen.getByTestId("start-visit"));
  const clipBtn = screen.getByText("Demo line").closest("button")!;
  fireEvent.click(clipBtn);
  fireEvent.click(clipBtn);
  fireEvent.click(clipBtn);

  await waitFor(() => expect(spy).toHaveBeenCalledTimes(1));
  await act(async () => {
    resolveStart({
      visit: sampleVisit("en"),
      next: { kind: "readback", path: null, text: "Done?", audio_url: null, picker: null, choices: null },
      transcript: "Demo line",
      source: "scripted",
      provider: { extraction: "rules", fell_back: false },
    });
  });
});

test("stale slow response after exiting a visit cannot overwrite newer idle state", async () => {
  let resolveStart!: (r: StepReply) => void;
  vi.spyOn(api, "sendTurn").mockImplementation(() => new Promise((r) => { resolveStart = r; }));

  render(
    <I18nContext.Provider value={makeI18n(makePack("en"))}>
      <VisitFlow caps={liveCaps} scenario={null} workerId="w-1" draft={null} onSaved={() => {}} />
    </I18nContext.Provider>,
  );

  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.change(screen.getByTestId("type-input"), { target: { value: "Slow report" } });
  fireEvent.click(screen.getByTestId("type-send"));
  expect(await screen.findByTestId("processing-understanding")).toBeTruthy();

  // Exit before slow response returns
  fireEvent.click(screen.getByTestId("exit-visit"));
  expect(await screen.findByTestId("start-visit")).toBeTruthy();

  // Late response resolves — must be ignored!
  await act(async () => {
    resolveStart({
      visit: sampleVisit("en"),
      next: { kind: "ask", path: "village", text: "Stale question?", audio_url: null, picker: null, choices: null },
      transcript: "Slow report",
      source: "typed",
      provider: { extraction: "rules", fell_back: false },
    });
  });

  expect(screen.getByTestId("start-visit")).toBeTruthy();
  expect(screen.queryByText("Stale question?")).toBeNull();
});

for (const [lang, expected] of [
  ["hi", "जानकारी समझी जा रही है…"],
  ["bn", "তথ্য বোঝা হচ্ছে…"],
  ["en", "Understanding the information..."],
] as const) {
  test(`localized understanding message renders cleanly in ${lang}`, async () => {
    vi.spyOn(api, "sendTurn").mockImplementation(() => new Promise(() => {}));

    render(
      <I18nContext.Provider value={makeI18n(makePack(lang))}>
        <VisitFlow caps={liveCaps} scenario={null} workerId="w-1" draft={null} onSaved={() => {}} />
      </I18nContext.Provider>,
    );

    fireEvent.click(screen.getByTestId("start-visit"));
    fireEvent.change(screen.getByTestId("type-input"), { target: { value: "test" } });
    fireEvent.click(screen.getByTestId("type-send"));
    expect((await screen.findAllByText(expected)).length).toBeGreaterThan(0);
  });
}

test("parent re-renders while processing do not remount skeleton DOM nodes", async () => {
  vi.spyOn(api, "sendTurn").mockImplementation(() => new Promise(() => {}));
  const i18n = makeI18n(makePack("en"));

  const { rerender } = render(
    <I18nContext.Provider value={i18n}>
      <VisitFlow caps={liveCaps} scenario={null} workerId="w-1" draft={null} onSaved={() => {}} />
    </I18nContext.Provider>,
  );

  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.change(screen.getByTestId("type-input"), { target: { value: "Visited 10 houses" } });
  fireEvent.click(screen.getByTestId("type-send"));

  const skeletonSection = await screen.findByTestId("processing-understanding");
  const firstBar = skeletonSection.querySelector(".skeleton");
  expect(firstBar).toBeTruthy();

  // Simulate periodic capabilities refresh from AshaApp parent
  rerender(
    <I18nContext.Provider value={i18n}>
      <VisitFlow
        caps={{ ...liveCaps, mode: "live" }}
        scenario={null}
        workerId="w-1"
        draft={null}
        onSaved={() => {}}
      />
    </I18nContext.Provider>,
  );

  expect(screen.getByTestId("processing-understanding")).toBe(skeletonSection);
  expect(screen.getByTestId("processing-understanding").querySelector(".skeleton")).toBe(firstBar);
});
