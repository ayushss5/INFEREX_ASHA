import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { VisitFlow } from "../src/asha/VisitFlow";
import * as api from "../src/lib/api";
import * as recorder from "../src/lib/audio/recorder";
import { speech } from "../src/shared/audio";
import type { AppMode } from "../src/lib/mode";
import type { Capabilities, LanguagePackInfo, Scenario } from "../src/lib/types";
import { I18nContext, makeI18n } from "../src/shared/i18n";

const pack: LanguagePackInfo = {
  code: "hi", dir: "ltr", fonts: [], verified: false, choices: {},
  ui: { start_visit: "START", speak: "SPEAK", stop: "STOP", choose_clip: "CLIPS", scripted_tag: "S", type_instead: "TYPE", send: "SEND",
    mic_denied: "MIC-DENIED", mic_policy: "MIC-POLICY", mic_no_device: "MIC-NONE", mic_busy: "MIC-BUSY", mic_failed: "MIC-FAILED",
    recording_silent: "SILENT", stt_no_language: "NO-LANGUAGE", stt_unavailable: "STT-DOWN",
    mic_starting: "STARTING MIC", listening: "LISTENING" },
  prompts: { press_to_speak: "PRESS", too_short: "TOO-SHORT", network_retry: "NET" },
};
const caps = { mode: "mixed", stt: { provider: "ai4bharat-indicconformer", live: true, languages: ["hi", "bn"] }, extraction: { provider: "rules", live: false },
  tts: { provider: "prerecorded", live: false }, external_audio: false, languages: [] } as Capabilities;
const scenario: Scenario = { synthetic: true, steps: [{ id: "visit_main", transcript: "आज…", audio_url: null }], replies: { start: ["visit_main"] } };

const renderFlow = (c: Capabilities = caps, mode: AppMode = "live") => render(
  <I18nContext.Provider value={makeI18n(pack)}>
    <VisitFlow caps={c} scenario={scenario} workerId="w" draft={null} mode={mode} onSaved={() => {}} />
  </I18nContext.Provider>,
);

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

test("permission refused: says so in her language, keeps typing, never swaps in scripted lines", async () => {
  vi.spyOn(recorder, "startRecording").mockRejectedValue(new recorder.MicUnavailable("denied"));
  renderFlow();
  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.click(screen.getByTestId("mic"));
  expect(await screen.findByText("MIC-DENIED")).toBeTruthy();
  expect(screen.queryByText("आज…")).toBeNull();                     // no demo data in live mode
  expect(screen.getByTestId("type-input")).toBeTruthy();
  expect(screen.getByTestId("mic")).toBeTruthy();                   // she can allow it and press again
});

test("a window that may not use the microphone (an editor's built-in browser) says to open a real browser", async () => {
  vi.spyOn(recorder, "startRecording").mockRejectedValue(new recorder.MicUnavailable("policy"));
  renderFlow();
  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.click(screen.getByTestId("mic"));
  expect(await screen.findByText("MIC-POLICY")).toBeTruthy();
  expect(screen.queryByTestId("mic")).toBeNull();                   // pressing again cannot work in this window
  expect(screen.getByTestId("type-input")).toBeTruthy();
});

for (const [reason, text] of [["no_device", "MIC-NONE"], ["busy", "MIC-BUSY"], ["failed", "MIC-FAILED"]] as const) {
  test(`microphone problem "${reason}" is named, not swallowed`, async () => {
    vi.spyOn(recorder, "startRecording").mockRejectedValue(new recorder.MicUnavailable(reason));
    renderFlow();
    fireEvent.click(screen.getByTestId("start-visit"));
    fireEvent.click(screen.getByTestId("mic"));
    expect(await screen.findByText(text)).toBeTruthy();
  });
}

test("an unexpected error while starting is reported too (it used to be swallowed)", async () => {
  vi.spyOn(recorder, "startRecording").mockRejectedValue(new TypeError("boom"));
  renderFlow();
  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.click(screen.getByTestId("mic"));
  expect(await screen.findByText("MIC-FAILED")).toBeTruthy();
});

test("a new voice visit speaks its opening prompt and shows when the mic is actually listening", async () => {
  const prepare = vi.spyOn(api, "prepareSpeech").mockResolvedValue({ audio_url: "/opening.wav" });
  const play = vi.spyOn(speech, "play").mockResolvedValue();
  vi.spyOn(recorder, "startRecording").mockResolvedValue({ stop: async () => new Float32Array() });
  renderFlow({ ...caps, tts: { provider: "ai4bharat-tts", live: true, languages: ["hi"] } });
  fireEvent.click(screen.getByTestId("start-visit"));
  await waitFor(() => expect(play).toHaveBeenCalledWith("/opening.wav"));
  expect(prepare).toHaveBeenCalledWith("hi", "PRESS");
  fireEvent.click(screen.getByTestId("mic"));
  expect(screen.getByTestId("prompt").textContent).toBe("STARTING MIC");
  await waitFor(() => expect(screen.getByTestId("prompt").textContent).toBe("LISTENING"));
});

async function record(samples: Float32Array) {
  vi.spyOn(recorder, "startRecording").mockResolvedValue({ stop: async () => samples });
  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.click(screen.getByTestId("mic"));
  await waitFor(() => expect(screen.getByTestId("mic").getAttribute("aria-pressed")).toBe("true"));
  fireEvent.click(screen.getByTestId("mic"));
}

test("too-short recording asks again and never calls the server", async () => {
  const turn = vi.spyOn(api, "sendTurn");
  const tr = vi.spyOn(api, "transcribe");
  renderFlow();
  await record(Float32Array.from({ length: 1600 }, () => 0.2));
  expect(await screen.findByText("TOO-SHORT")).toBeTruthy();
  expect(turn).not.toHaveBeenCalled();
  expect(tr).not.toHaveBeenCalled();
});

test("a silent recording is called silence, and never sent", async () => {
  const tr = vi.spyOn(api, "transcribe");
  renderFlow();
  await record(new Float32Array(32000));
  expect(await screen.findByText("SILENT")).toBeTruthy();
  expect(tr).not.toHaveBeenCalled();
});

test("a language the speech service does not cover says so and offers typing, with no scripted lines", () => {
  renderFlow({ ...caps, stt: { provider: "ai4bharat-indicconformer", live: true, languages: ["bn"] } });
  fireEvent.click(screen.getByTestId("start-visit"));
  expect(screen.queryByTestId("mic")).toBeNull();
  expect(screen.getByTestId("input-note").textContent).toBe("NO-LANGUAGE");
  expect(screen.queryByText("आज…")).toBeNull();
  expect(screen.getByTestId("type-input")).toBeTruthy();
});

test("with speech recognition down, live mode says so instead of showing demo lines", () => {
  renderFlow({ ...caps, stt: { provider: "scripted", live: false, languages: [] } });
  fireEvent.click(screen.getByTestId("start-visit"));
  expect(screen.getByTestId("input-note").textContent).toBe("STT-DOWN");
  expect(screen.queryByText("आज…")).toBeNull();
});

test("demo mode, chosen explicitly, offers the scripted lines", () => {
  renderFlow(caps, "demo");
  fireEvent.click(screen.getByTestId("start-visit"));
  expect(screen.getByText("आज…")).toBeTruthy();
  expect(screen.queryByTestId("mic")).toBeNull();
});
