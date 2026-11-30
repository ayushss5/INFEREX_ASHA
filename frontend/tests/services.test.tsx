import { afterEach, expect, test, vi } from "vitest";
import { serviceRows } from "../src/asha/ServiceStatus";
import { classifyMicError, micPrecheck } from "../src/lib/audio/mic";
import { initialMode } from "../src/lib/mode";
import type { Capabilities, CloudState, Services } from "../src/lib/types";

const up: Services = {
  api: { ok: true },
  database: { ok: true, provider: "sqlite", backend: "sqlite", fallback: false, detail: null },
  asr: { ok: true, configured: true, provider: "ai4bharat-indicconformer", languages: ["hi", "bn"], detail: null },
  ollama: { ok: true, configured: true, url: "http://host.docker.internal:11434", detail: null },
  gemma: { ok: true, configured: true, model: "gemma4:latest", installed: true, loaded: true, detail: null },
  tts: { ok: true, configured: true, provider: "ai4bharat-tts", model: "ai4bharat/indic-parler-tts", languages: ["hi", "bn", "en"], detail: null },
};
const caps = (services: Services) => ({ mode: "live", stt: { provider: "x", live: true }, extraction: { provider: "x", live: true },
  tts: { provider: "x", live: true }, external_audio: false, languages: [], services }) as Capabilities;
const level = (rows: ReturnType<typeof serviceRows>, key: string) => rows.find((r) => r.key === key)!;
const micOk = { ok: true, problem: null, permission: "granted" as const };

afterEach(() => { vi.restoreAllMocks(); localStorage.clear(); });

test("Hindi speech and inference await real requests even when the models are loaded", () => {
  const rows = serviceRows(caps(up), micOk, "hi");
  expect(rows.map((r) => r.level)).toEqual(["ok", "ok", "ready", "ok", "ready", "ready", "ok"]);
});

test("successful transcription, structured extraction and browser playback are verified", () => {
  const rows = serviceRows(caps(up), micOk, "hi", { asr: "passed", gemma: "passed", tts: "passed" });
  expect(rows.map((r) => r.level)).toEqual(["ok", "ok", "ok", "ok", "ok", "ok", "ok"]);
  expect(level(rows, "gemma").note).toContain("valid structured output");
});

test("a failed request needs attention even when the model reports ready", () => {
  const rows = serviceRows(caps(up), micOk, "hi", { asr: "failed", gemma: "failed", tts: "failed" });
  for (const key of ["asr", "gemma", "tts"]) expect(level(rows, key).level).toBe("partial");
});

test("a disconnected backend invalidates cached service readiness", () => {
  const rows = serviceRows(caps(up), micOk, "hi", { asr: "passed" }, false);
  expect(level(rows, "api").level).toBe("down");
  expect(level(rows, "asr").note).toContain("Could not check");
  expect(level(rows, "mic").level).toBe("ok");
});

test("the browser microphone stays unverified before permission is granted", () => {
  const rows = serviceRows(caps(up), { ok: true, problem: null, permission: "prompt" }, "hi");
  expect(level(rows, "mic")).toMatchObject({ level: "ready", note: expect.stringContaining("grant permission") });
});

test("English: speech recognition works but not for English, and the panel says so", () => {
  const asr = level(serviceRows(caps(up), micOk, "en"), "asr");
  expect(asr.level).toBe("partial");
  expect(asr.note).toContain("English is unsupported");
});

test("Gemma missing from Ollama is a failure with the server's reason, not a green light", () => {
  const rows = serviceRows(caps({ ...up, gemma: { ok: false, configured: true, model: "gemma4:latest", installed: false, loaded: false,
    detail: "model gemma4:latest is not installed in Ollama" } }), micOk, "hi");
  expect(level(rows, "gemma")).toMatchObject({ level: "down", note: "model gemma4:latest is not installed in Ollama" });
  expect(level(rows, "ollama").level).toBe("ok");
});

test.each([["connecting", "ready"], ["unverified", "ready"], ["available", "ok"],
  ["unavailable", "down"], ["configuration", "down"]] as const)("cloud state %s is localized", (cloud, expected) => {
  const snapshot = caps(up);
  snapshot.extraction.cloud = cloud satisfies CloudState;
  const notes = ["en", "hi", "bn"].map((lang) => {
    const rows = serviceRows(snapshot, micOk, lang);
    expect(rows.some((row) => row.key === "ollama")).toBe(false);
    expect(level(rows, "gemma")).toMatchObject({ level: expected, lang });
    return level(rows, "gemma").note;
  });
  expect(new Set(notes).size).toBe(3);
});

test("unconfigured speech output is optional and a configured failure stays visible", () => {
  const rows = serviceRows(caps({ ...up, tts: { ok: false, configured: false, languages: [], detail: "not configured: start the text-to-speech service and set TTS_URL" } }), micOk, "hi");
  expect(level(rows, "tts")).toMatchObject({ level: "optional" });
  expect(level(rows, "browser-tts").note).toContain("Read-back is available as text");
  const failed = serviceRows(caps({ ...up, tts: { ok: false, configured: true, detail: "Configured service unreachable" } }), micOk, "hi");
  expect(level(failed, "tts")).toMatchObject({ level: "down", note: "Configured service unreachable" });
});

test("a database on the fallback is flagged", () => {
  const rows = serviceRows(caps({ ...up, database: { ok: true, provider: "sqlite", backend: "sqlite", fallback: true, detail: "Supabase unreachable" } }), micOk, "hi");
  expect(level(rows, "db").level).toBe("partial");
});

test("a microphone this window may not use is named as such", () => {
  const rows = serviceRows(caps(up), { ok: false, problem: "policy", permission: "unknown" }, "hi");
  expect(level(rows, "mic")).toMatchObject({ level: "down" });
  expect(level(rows, "mic").note).toContain("Chrome");
});

test("getUserMedia errors are told apart", () => {
  const err = (name: string) => new DOMException("x", name);
  expect(classifyMicError(err("NotAllowedError"))).toBe("denied");
  expect(classifyMicError(err("NotFoundError"))).toBe("no_device");
  expect(classifyMicError(err("NotReadableError"))).toBe("busy");
  expect(classifyMicError(new TypeError("x"))).toBe("failed");
});

test("a permissions policy that blocks the microphone turns a refusal into 'policy'", () => {
  Object.defineProperty(document, "featurePolicy", { configurable: true, value: { allowsFeature: (f: string) => f !== "microphone" } });
  try {
    expect(classifyMicError(new DOMException("x", "NotAllowedError"))).toBe("policy");
  } finally {
    delete (document as unknown as { featurePolicy?: unknown }).featurePolicy;
  }
});

test("no getUserMedia (an old or locked-down browser) is 'unsupported' before anything is asked", () => {
  const md = navigator.mediaDevices;
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: undefined });
  try {
    expect(micPrecheck()).toBe("unsupported");
  } finally {
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: md });
  }
});

test("live is the default unless the URL requests demo mode", () => {
  expect(initialMode("")).toBe("live");
  expect(initialMode("?demo=1")).toBe("demo");
  expect(initialMode("")).toBe("live");
  expect(initialMode("?demo=0")).toBe("live");
  expect(initialMode("")).toBe("live");
});
