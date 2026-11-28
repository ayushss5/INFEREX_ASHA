import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { SpeechControl } from "../src/asha/SpeechControl";
import { VisitFlow } from "../src/asha/VisitFlow";
import * as api from "../src/lib/api";
import * as recorder from "../src/lib/audio/recorder";
import type { Capabilities, Field, LanguagePackInfo, StepReply, Visit } from "../src/lib/types";
import { speech } from "../src/shared/audio";
import { I18nContext, makeI18n } from "../src/shared/i18n";

const pack = { code: "hi", dir: "ltr", fonts: [], verified: false, choices: {},
  ui: { start_visit: "START", speak: "SPEAK", stop: "STOP", type_instead: "TYPE", send: "SEND", speak_again: "AGAIN",
    speak_stop: "HUSH", speech_preparing: "PREPARING", speech_failed: "NO-SPEECH", heard_title: "HEARD", record_again: "REC" },
  prompts: { press_to_speak: "PRESS", too_short: "TOO-SHORT", network_retry: "NET" } } as LanguagePackInfo;
const caps = { mode: "live", stt: { provider: "ai4bharat-indicconformer", live: true, languages: ["hi"] },
  extraction: { provider: "ollama:gemma4:latest", live: true }, tts: { provider: "ai4bharat-tts", live: true, languages: ["hi"] },
  external_audio: false, languages: [] } as Capabilities;
const blank: Field = { value: null, evidence: null, confidence: null, status: "missing", source: "extracted" };
const visit: Visit = { id: "v", worker_id: "w", language: "hi", village: blank, households_visited: blank, entries: [], transcript: [],
  transcript_sources: [], history: [], is_synthetic: false, confirmed_at: null };
const reply = (text: string, audio: string | null): StepReply => ({ visit, transcript: "x", source: "typed",
  next: { kind: "ask", path: "village", text, audio_url: audio, picker: null, choices: null }, provider: { extraction: "gemma", fell_back: false } });

let played: string[];
let player: HTMLMediaElement | null;   // the one element the app speaks through
beforeEach(() => {
  played = [];
  player = null;
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(function (this: HTMLMediaElement) {
    played.push(this.getAttribute("src") ?? "");
    player = this;
    return Promise.resolve();
  });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); speech.clear(); });

const renderFlow = (mode: "live" | "demo" = "live") => render(
  <I18nContext.Provider value={makeI18n(pack)}>
    <VisitFlow caps={caps} scenario={null} workerId="w" draft={null} mode={mode} onSaved={() => {}} />
  </I18nContext.Provider>,
);

async function typeAndSend(text: string) {
  fireEvent.change(screen.getByTestId("type-input"), { target: { value: text } });
  fireEvent.click(screen.getByTestId("type-send"));
}

test("each new question is spoken as it arrives, and can be stopped and heard again", async () => {
  vi.spyOn(api, "sendTurn").mockResolvedValue(reply("आप आज किस गाँव में गईं?", "/api/speak/hi/aaaa"));
  renderFlow();
  fireEvent.click(screen.getByTestId("start-visit"));
  await typeAndSend("बारह घर गई");
  await waitFor(() => expect(played).toContain("/api/speak/hi/aaaa"));
  fireEvent.click(await screen.findByTestId("speech-stop"));
  expect(speech.state).toBe("idle");
  fireEvent.click(screen.getByTestId("speech-replay"));
  expect(played.filter((u) => u === "/api/speak/hi/aaaa")).toHaveLength(2);
});

test("a question without audio shows no speech controls and is never 'spoken' from an old one", async () => {
  vi.spyOn(api, "sendTurn").mockResolvedValue(reply("सवाल", null));
  renderFlow();
  fireEvent.click(screen.getByTestId("start-visit"));
  await typeAndSend("बारह घर गई");
  await waitFor(() => expect(screen.getByTestId("prompt").textContent).toBe("सवाल"));
  expect(screen.queryByTestId("speech")).toBeNull();
  expect(played.filter((u) => u.startsWith("/api/speak"))).toEqual([]);
});

test("a turn that resolves after leaving the visit cannot start playback", async () => {
  vi.spyOn(api, "prepareSpeech").mockResolvedValue({ audio_url: null });
  let resolve!: (result: StepReply) => void;
  const turn = vi.spyOn(api, "sendTurn").mockImplementation(() => new Promise((replyReady) => { resolve = replyReady; }));
  const flow = renderFlow();
  fireEvent.click(screen.getByTestId("start-visit"));
  await typeAndSend("बारह घर गई");
  expect(turn).toHaveBeenCalled();
  flow.unmount();
  await act(async () => { resolve(reply("पुराना सवाल", "/api/speak/hi/abandoned")); });
  expect(played).not.toContain("/api/speak/hi/abandoned");
});

test("a speech preparation failure leaves the instructions visible and reports the issue", async () => {
  const onServiceCheck = vi.fn();
  vi.spyOn(api, "prepareSpeech").mockRejectedValue(new api.ServerError(503, "unavailable"));
  render(<I18nContext.Provider value={makeI18n(pack)}>
    <VisitFlow caps={caps} scenario={null} workerId="w" draft={null} onSaved={() => {}} onServiceCheck={onServiceCheck} />
  </I18nContext.Provider>);
  fireEvent.click(screen.getByTestId("start-visit"));
  expect(await screen.findByText("NO-SPEECH")).toBeTruthy();
  expect(screen.getByTestId("prompt").textContent).toBe("PRESS");
  expect(onServiceCheck).toHaveBeenCalledWith("tts", "failed");
  expect(screen.queryByTestId("speech-replay")).toBeNull();
});

test("pressing the microphone silences the question, so the app never records its own voice", async () => {
  vi.spyOn(api, "sendTurn").mockResolvedValue(reply("सवाल", "/api/speak/hi/bbbb"));
  vi.spyOn(recorder, "startRecording").mockResolvedValue({ stop: async () => new Float32Array(16000) });
  const pause = vi.spyOn(HTMLMediaElement.prototype, "pause");
  renderFlow();
  fireEvent.click(screen.getByTestId("start-visit"));
  await typeAndSend("बारह घर गई");
  await waitFor(() => expect(played).toContain("/api/speak/hi/bbbb"));
  pause.mockClear();
  fireEvent.click(screen.getByTestId("mic"));
  await waitFor(() => expect(pause).toHaveBeenCalled());
  expect(speech.state).toBe("idle");
});

test("audio for a question that is no longer current never takes over", async () => {
  // the first question's audio is slow to load; the conversation moves on before it starts
  speech.clear();
  let firstDone = false;
  const first = speech.play("/api/speak/hi/old").then(() => { firstDone = true; });
  const second = speech.play("/api/speak/hi/new");
  await first;
  expect(firstDone).toBe(true);                            // the replaced request is settled at once
  expect(player!.getAttribute("src")).toBe("/api/speak/hi/new");
  act(() => { player!.dispatchEvent(new Event("playing")); });
  expect(speech.url).toBe("/api/speak/hi/new");
  expect(speech.state).toBe("playing");
  act(() => { player!.dispatchEvent(new Event("ended")); });
  await second;
  expect(speech.state).toBe("idle");
});

test("a failed synthesis shows the text-only notice and the visit goes on", async () => {
  speech.clear();
  render(<I18nContext.Provider value={makeI18n(pack)}><SpeechControl url="/api/speak/hi/cccc" /></I18nContext.Provider>);
  const done = speech.play("/api/speak/hi/cccc");
  act(() => { player!.dispatchEvent(new Event("error")); });
  await done;
  expect(await screen.findByText("NO-SPEECH")).toBeTruthy();
  expect(screen.getByTestId("speech-replay")).toBeTruthy();
});

test("demo mode tells the server, so what is recorded is marked as demo data", async () => {
  const turn = vi.spyOn(api, "sendTurn").mockResolvedValue(reply("सवाल", null));
  renderFlow("demo");
  fireEvent.click(screen.getByTestId("start-visit"));
  await typeAndSend("बारह घर गई");
  await waitFor(() => expect(turn).toHaveBeenCalled());
  expect(turn.mock.calls[0][5]).toBe(true);
});

test("live mode does not", async () => {
  const turn = vi.spyOn(api, "sendTurn").mockResolvedValue(reply("सवाल", null));
  renderFlow("live");
  fireEvent.click(screen.getByTestId("start-visit"));
  await typeAndSend("बारह घर गई");
  await waitFor(() => expect(turn).toHaveBeenCalled());
  expect(turn.mock.calls[0][5]).toBe(false);
});
