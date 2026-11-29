import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { VisitFlow } from "../src/asha/VisitFlow";
import * as api from "../src/lib/api";
import * as recorder from "../src/lib/audio/recorder";
import type { Capabilities, Field, LanguagePackInfo, Scenario, StepReply, Visit } from "../src/lib/types";
import { I18nContext, makeI18n } from "../src/shared/i18n";

// the real Hindi and Bengali wording, as in languages/<code>/ui.json and prompts.json
const TEXT: Record<string, { ui: Record<string, string>; prompts: Record<string, string> }> = {
  hi: { ui: { start_visit: "नई विज़िट", speak: "बोलिए", stop: "रोकें", type_instead: "लिखकर बताइए", send: "भेजें", choose_clip: "डेमो: इनमें से एक वाक्य चुनिए", scripted_tag: "स्क्रिप्टेड", typed_tag: "टाइप किया", spoken_tag: "बोला गया", stt_unavailable: "बोलकर पहचान अभी काम नहीं कर रही है। कृपया नीचे लिखकर बताइए।", recording_unusable: "रिकॉर्डिंग इस्तेमाल नहीं हो सकी। कृपया फिर से रिकॉर्ड कीजिए।", mic_unavailable: "माइक नहीं मिला। नीचे दिए गए विकल्प चुनिए।", transcript_title: "आपने कहा", stt_failed: "STT-FAILED", recording_too_long: "TOO-LONG", heard_title: "हमने सुना:", record_again: "फिर से रिकॉर्ड करें" },
        prompts: { press_to_speak: "आज की विज़िट बताने के लिए बटन दबाइए।", too_short: "आवाज़ साफ़ नहीं आई। कृपया फिर से बोलिए।", network_retry: "इंटरनेट नहीं मिल रहा। दोबारा कोशिश कीजिए।" } },
  bn: { ui: { start_visit: "নতুন ভিজিট", speak: "বলুন", stop: "থামান", type_instead: "লিখে বলুন", send: "পাঠান", choose_clip: "ডেমো: এর মধ্যে একটা বাক্য বেছে নিন", scripted_tag: "স্ক্রিপ্টেড", typed_tag: "লিখে দেওয়া", spoken_tag: "বলা হয়েছে", stt_unavailable: "কথা শুনে লেখার ব্যবস্থা এখন কাজ করছে না। দয়া করে নিচে লিখে জানান।", recording_unusable: "রেকর্ডিংটি ব্যবহার করা যায়নি। দয়া করে আবার রেকর্ড করুন।", mic_unavailable: "মাইক পাওয়া যায়নি। নিচের বিকল্প থেকে বেছে নিন।", transcript_title: "আপনি যা বললেন" },
        prompts: { press_to_speak: "আজকের ভিজিটের কথা বলতে বোতাম টিপুন।", too_short: "আওয়াজ পরিষ্কার আসেনি। আবার বলুন।", network_retry: "ইন্টারনেট পাওয়া যাচ্ছে না। আবার চেষ্টা করুন।" } },
};
const packFor = (lang: string): LanguagePackInfo =>
  ({ code: lang, dir: "ltr", fonts: [], verified: false, choices: {}, ui: TEXT[lang].ui, prompts: TEXT[lang].prompts });
const live = (langs: string[]) => ({ mode: "mixed", stt: { provider: "ai4bharat-indicconformer", live: true, languages: langs },
  extraction: { provider: "rules", live: false }, tts: { provider: "prerecorded", live: false }, external_audio: false,
  languages: [] }) as Capabilities;
const scenario: Scenario = { synthetic: true, steps: [], replies: {} };
const speech = () => Float32Array.from({ length: 16000 }, (_, i) => 0.2 * Math.sin((2 * Math.PI * 220 * i) / 16000));

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

function renderFlow(lang: string, caps: Capabilities) {
  const pack = packFor(lang);
  const onSpeechUnavailable = vi.fn();
  const onServiceCheck = vi.fn();
  const ui = (c: Capabilities) => (
    <I18nContext.Provider value={makeI18n(pack)}>
      <VisitFlow caps={c} scenario={scenario} workerId="w" draft={null} onSaved={() => {}} onSpeechUnavailable={onSpeechUnavailable}
        onServiceCheck={onServiceCheck} />
    </I18nContext.Provider>
  );
  const view = render(ui(caps));
  return { pack, onSpeechUnavailable, onServiceCheck, rerender: (c: Capabilities) => view.rerender(ui(c)) };
}

async function speakAndStop() {
  vi.spyOn(recorder, "startRecording").mockResolvedValue({ stop: async () => speech() });
  fireEvent.click(screen.getByTestId("start-visit"));
  fireEvent.click(screen.getByTestId("mic"));
  await waitFor(() => expect(screen.getByTestId("mic").getAttribute("aria-pressed")).toBe("true"));
  fireEvent.click(screen.getByTestId("mic"));
}

for (const lang of ["hi", "bn"]) {
  test(`${lang}: speech service down (503) says so, offers typing and hides the mic`, async () => {
    const { pack, onSpeechUnavailable } = renderFlow(lang, live(["hi", "bn"]));
    vi.spyOn(api, "transcribe").mockRejectedValue(new api.ServerError(503, "live speech recognition is unavailable right now"));
    await speakAndStop();
    expect(await screen.findByText(pack.ui.stt_unavailable)).toBeTruthy();
    expect(screen.queryByText(pack.prompts.network_retry)).toBeNull();
    expect(screen.queryByTestId("mic")).toBeNull();
    expect(screen.getByTestId("type-input")).toBeTruthy();
    expect(onSpeechUnavailable).toHaveBeenCalledTimes(1);
  });

  test(`${lang}: an unusable recording (422) asks to record again and keeps the mic`, async () => {
    const { pack, onSpeechUnavailable } = renderFlow(lang, live(["hi", "bn"]));
    vi.spyOn(api, "transcribe").mockRejectedValue(new api.ServerError(422, "the recording could not be used; please record again"));
    await speakAndStop();
    expect(await screen.findByText(pack.ui.recording_unusable)).toBeTruthy();
    expect(screen.queryByText(pack.prompts.network_retry)).toBeNull();
    expect(screen.getByTestId("mic")).toBeTruthy();
    expect(onSpeechUnavailable).not.toHaveBeenCalled();
  });
}

test("a real network failure is still reported as a connection problem", async () => {
  const { pack } = renderFlow("hi", live(["hi"]));
  vi.spyOn(api, "transcribe").mockRejectedValue(new api.NetworkError("Failed to fetch"));
  await speakAndStop();
  expect(await screen.findByText(pack.prompts.network_retry)).toBeTruthy();
});

test("the mic returns only once the app has verified speech recognition is available again", async () => {
  const caps = live(["hi", "bn"]);
  const { rerender } = renderFlow("hi", caps);
  vi.spyOn(api, "transcribe").mockRejectedValue(new api.ServerError(503, "unavailable"));
  await speakAndStop();
  await waitFor(() => expect(screen.queryByTestId("mic")).toBeNull());
  rerender({ ...caps, stt: { provider: "scripted", live: false, languages: [] } });   // re-checked: still down
  expect(screen.queryByTestId("mic")).toBeNull();
  rerender({ ...caps });                                                                 // re-checked: available
  expect(await screen.findByTestId("mic")).toBeTruthy();
});

test("a spoken report is sent and shown as spoken, not typed", async () => {
  const { pack, onServiceCheck } = renderFlow("bn", live(["bn"]));
  vi.spyOn(api, "transcribe").mockResolvedValue({ transcript: "আজ সোনারপুরে বারোটা বাড়ি গেলাম" });
  const blank: Field = { value: null, evidence: null, confidence: null, status: "missing", source: "extracted" };
  const visit: Visit = { id: "v", worker_id: "w", language: "bn", village: { ...blank, value: "সোনারপুর", status: "confirmed" },
    households_visited: { ...blank, value: 12, status: "confirmed" }, entries: [], transcript: ["আজ সোনারপুরে বারোটা বাড়ি গেলাম"],
    transcript_sources: ["live"], history: [], is_synthetic: true, confirmed_at: null };
  const reply: StepReply = { visit, next: { kind: "ask", path: "village", text: "?", audio_url: null, picker: null, choices: null },
    transcript: "আজ সোনারপুরে বারোটা বাড়ি গেলাম", source: "live", provider: { extraction: "rules", fell_back: false } };
  const turn = vi.spyOn(api, "sendTurn").mockResolvedValue(reply);
  await speakAndStop();
  // she sees exactly what was recognised before anything is sent
  const box = await screen.findByTestId("heard-text") as HTMLTextAreaElement;
  expect(box.value).toBe("আজ সোনারপুরে বারোটা বাড়ি গেলাম");
  expect(onServiceCheck).toHaveBeenCalledWith("asr", "passed");
  expect(turn).not.toHaveBeenCalled();
  fireEvent.click(screen.getByTestId("heard-send"));
  await waitFor(() => expect(turn).toHaveBeenCalled());
  expect(turn.mock.calls[0][2]).toMatchObject({ kind: "start", transcript: "আজ সোনারপুরে বারোটা বাড়ি গেলাম", source: "live" });
  expect(await screen.findByText(pack.ui.spoken_tag)).toBeTruthy();
  expect(screen.queryByText(pack.ui.typed_tag)).toBeNull();
});

test("a transcript she corrects before sending is sent as she wrote it, marked typed", async () => {
  renderFlow("hi", live(["hi"]));
  vi.spyOn(api, "transcribe").mockResolvedValue({ transcript: "आज रामपुर में बालक घर गई" });  // ASR heard बालक for बारह
  const turn = vi.spyOn(api, "sendTurn").mockRejectedValue(new api.NetworkError("x"));
  await speakAndStop();
  const box = await screen.findByTestId("heard-text");
  fireEvent.change(box, { target: { value: "आज रामपुर में बारह घर गई" } });
  fireEvent.click(screen.getByTestId("heard-send"));
  await waitFor(() => expect(turn).toHaveBeenCalled());
  expect(turn.mock.calls[0][2]).toMatchObject({ transcript: "आज रामपुर में बारह घर गई", source: "typed" });
});

test("record again throws the heard text away and listens again", async () => {
  renderFlow("hi", live(["hi"]));
  vi.spyOn(api, "transcribe").mockResolvedValue({ transcript: "गलत" });
  const turn = vi.spyOn(api, "sendTurn");
  await speakAndStop();
  await screen.findByTestId("heard-text");
  fireEvent.click(screen.getByTestId("record-again"));
  await waitFor(() => expect(screen.queryByTestId("heard-text")).toBeNull());
  expect(turn).not.toHaveBeenCalled();
  await waitFor(() => expect(screen.getByTestId("mic").getAttribute("aria-pressed")).toBe("true"));
});

test("a failure on this one recording (502) asks to try again and keeps the mic", async () => {
  const { onSpeechUnavailable, onServiceCheck } = renderFlow("hi", live(["hi"]));
  vi.spyOn(api, "transcribe").mockRejectedValue(new api.ServerError(502, "speech recognition failed on this recording"));
  await speakAndStop();
  expect(await screen.findByText("STT-FAILED")).toBeTruthy();
  expect(screen.getByTestId("mic")).toBeTruthy();
  expect(onServiceCheck).toHaveBeenCalledWith("asr", "failed");
  expect(onSpeechUnavailable).not.toHaveBeenCalled();
});

test("a recording that is too long (413) says so", async () => {
  renderFlow("hi", live(["hi"]));
  vi.spyOn(api, "transcribe").mockRejectedValue(new api.ServerError(413, "recording is too long"));
  await speakAndStop();
  expect(await screen.findByText("TOO-LONG")).toBeTruthy();
});
