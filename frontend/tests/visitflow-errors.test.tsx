import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { VisitFlow } from "../src/asha/VisitFlow";
import * as api from "../src/lib/api";
import type { Capabilities, LanguagePackInfo, Scenario } from "../src/lib/types";
import { I18nContext, makeI18n } from "../src/shared/i18n";

const pack = { code: "hi", dir: "ltr", fonts: [], verified: false, choices: {},
  ui: { start_visit: "START", choose_clip: "CLIPS", scripted_tag: "S", type_instead: "TYPE", send: "SEND", retry: "RETRY" },
  prompts: { press_to_speak: "PRESS", too_short: "TOO-SHORT", network_retry: "NET" } } as LanguagePackInfo;
const caps = { mode: "demo", stt: { provider: "scripted", live: false }, extraction: { provider: "rules", live: false },
  tts: { provider: "prerecorded", live: false }, external_audio: false, languages: [] } as Capabilities;
const scenario: Scenario = { synthetic: true, steps: [{ id: "visit_main", transcript: "आज…", audio_url: null }], replies: { start: ["visit_main"] } };

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

function start() {
  render(<I18nContext.Provider value={makeI18n(pack)}>
    <VisitFlow caps={caps} scenario={scenario} workerId="w" draft={null} mode="demo" onSaved={() => {}} />
  </I18nContext.Provider>);
  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.click(screen.getByText("आज…"));
}

test("an empty transcript asks the worker to speak again", async () => {
  vi.spyOn(api, "sendTurn").mockRejectedValue(new api.ServerError(422, "empty transcript"));
  start();
  expect(await screen.findByText("TOO-SHORT")).toBeTruthy();
});

test("other rejections are not blamed on the worker's voice and offer a retry", async () => {
  vi.spyOn(api, "sendTurn").mockRejectedValue(new api.ServerError(422, "unknown demo clip"));
  start();
  expect(await screen.findByText("RETRY")).toBeTruthy();
  expect(screen.queryByText("TOO-SHORT")).toBeNull();
});
