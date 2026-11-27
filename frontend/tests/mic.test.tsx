import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { VisitFlow } from "../src/asha/VisitFlow";
import * as api from "../src/lib/api";
import * as recorder from "../src/lib/audio/recorder";
import type { Capabilities, LanguagePackInfo, Scenario } from "../src/lib/types";
import { I18nContext, makeI18n } from "../src/shared/i18n";

const pack: LanguagePackInfo = {
  code: "hi", dir: "ltr", fonts: [], verified: false, choices: {},
  ui: { mic_unavailable: "MIC-UNAVAILABLE", start_visit: "START", speak: "SPEAK", stop: "STOP", choose_clip: "CLIPS", scripted_tag: "S", type_instead: "TYPE", send: "SEND" },
  prompts: { press_to_speak: "PRESS", too_short: "TOO-SHORT", network_retry: "NET" },
};
const caps = { mode: "mixed", stt: { provider: "ai4bharat-indicconformer", live: true, languages: ["hi", "bn", "ta"] }, extraction: { provider: "rules", live: false },
  tts: { provider: "prerecorded", live: false }, external_audio: true, languages: [] } as Capabilities;
const scenario: Scenario = { synthetic: true, steps: [{ id: "visit_main", transcript: "आज…", audio_url: null }], replies: { start: ["visit_main"] } };

const renderFlow = (c: Capabilities = caps) => render(
  <I18nContext.Provider value={makeI18n(pack)}>
    <VisitFlow caps={c} scenario={scenario} workerId="w" draft={null} onSaved={() => {}} />
  </I18nContext.Provider>,
);

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

test("mic permission denied falls back to clip picker with a message (Review Focus 1)", async () => {
  vi.spyOn(recorder, "startRecording").mockRejectedValue(new recorder.MicUnavailable("denied"));
  renderFlow();
  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.click(screen.getByTestId("mic"));
  expect(await screen.findByText("MIC-UNAVAILABLE")).toBeTruthy();
  expect(screen.getByText("आज…")).toBeTruthy(); // scripted clip offered instead
});

test("too-short recording asks again and never calls the server (Review Focus 2)", async () => {
  vi.spyOn(recorder, "startRecording").mockResolvedValue({ stop: async () => new Float32Array(1600) });
  const turn = vi.spyOn(api, "sendTurn");
  const tr = vi.spyOn(api, "transcribe");
  renderFlow();
  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.click(screen.getByTestId("mic"));
  await waitFor(() => expect(screen.getByTestId("mic").getAttribute("aria-pressed")).toBe("true"));
  fireEvent.click(screen.getByTestId("mic"));
  expect(await screen.findByText("TOO-SHORT")).toBeTruthy();
  expect(turn).not.toHaveBeenCalled();
  expect(tr).not.toHaveBeenCalled();
});

test("no microphone for a language the live speech service does not support", () => {
  renderFlow({ ...caps, stt: { provider: "ai4bharat-indicconformer", live: true, languages: ["bn", "ta"] } });
  fireEvent.click(screen.getByTestId("start-visit"));
  expect(screen.queryByTestId("mic")).toBeNull();
  expect(screen.getByText("आज…")).toBeTruthy(); // scripted clip offered instead
});
