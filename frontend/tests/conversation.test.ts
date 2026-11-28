import { beforeEach, expect, test } from "vitest";
import { expectingFor, initialState, reduce, type ConvState } from "../src/lib/conversation";
import { clearDraft, loadDraft, saveDraft } from "../src/lib/lang";
import type { Next, StepReply, Visit } from "../src/lib/types";

const visit = { id: "v1", worker_id: "w", language: "hi", entries: [], transcript: [], history: [] } as unknown as Visit;
const next = (kind: Next["kind"], path: string | null = null): Next =>
  ({ kind, path, text: kind, audio_url: null, picker: null, choices: null });
const reply = (n: Next): StepReply =>
  ({ visit, next: n, transcript: "x", source: "scripted", provider: { extraction: "rules", fell_back: false } });

test("happy path phases", () => {
  let s: ConvState = reduce(initialState("hi"), { type: "START" });
  expect(s.phase).toBe("listening");
  const phases: string[] = [];
  for (const n of [next("ask", "entries/e/age_years"), next("readback"), next("readback"), next("ready_to_save")]) {
    s = reduce(s, { type: "UTTERANCE_SENT", request: { kind: "turn", clip_id: "c" } });
    expect(s.phase).toBe("processing");
    s = reduce(s, { type: "SERVER_REPLY", reply: reply(n) });
    phases.push(s.phase);
  }
  expect(phases).toEqual(["asking", "readback", "readback", "saving"]);
  s = reduce(s, { type: "SAVED", visit });
  expect(s.phase).toBe("saved");
});

test("network failure keeps the visit and offers retry of the last request", () => {
  // Review Focus 3
  let s = reduce(initialState("hi"), { type: "START" });
  s = reduce(s, { type: "SERVER_REPLY", reply: reply(next("ask", "p")) });
  s = reduce(s, { type: "UTTERANCE_SENT", request: { kind: "turn", transcript: "सात" } });
  s = reduce(s, { type: "FAILED", error: { kind: "network", message: "offline" } });
  expect(s.phase).toBe("error");
  expect(s.visit).toBe(visit);
  expect(s.lastRequest).toEqual({ kind: "turn", transcript: "सात" });
  s = reduce(s, { type: "RETRY" });
  expect(s.phase).toBe("processing");
});

test("transcript lines are recorded with their source", () => {
  let s = reduce(initialState("hi"), { type: "START" });
  s = reduce(s, { type: "SERVER_REPLY", reply: { ...reply(next("ask", "p")), transcript: "आज…", source: "typed" } });
  expect(s.lines).toEqual([{ who: "worker", text: "आज…", source: "typed" }, { who: "app", text: "ask" }]);
});

test("expectingFor increments attempts on repeat and picker", () => {
  expect(expectingFor(next("ask", "p"), undefined)).toEqual({ kind: "answer", path: "p", attempt: 0 });
  expect(expectingFor(next("readback"), undefined)).toEqual({ kind: "confirm", attempt: 0 });
  expect(expectingFor(next("repeat"), { kind: "confirm", attempt: 0 })).toEqual({ kind: "confirm", attempt: 1 });
  expect(expectingFor(next("repeat", "p"), { kind: "answer", path: "p", attempt: 0 })).toEqual({ kind: "answer", path: "p", attempt: 1 });
  expect(expectingFor(next("picker", "p"), { kind: "answer", path: "p", attempt: 1 })).toEqual({ kind: "answer", path: "p", attempt: 2 });
  expect(expectingFor(next("ask_correction"), { kind: "confirm", attempt: 0 })).toEqual({ kind: "correction" });
});

beforeEach(clearDraft);

test("an in-progress visit is kept as a draft while the page is open", () => {
  let s = reduce(initialState("hi"), { type: "START" });
  s = reduce(s, { type: "SERVER_REPLY", reply: reply(next("ask", "p")) });
  saveDraft(s);
  const d = loadDraft();
  expect(d?.lang).toBe("hi");
  expect(d?.visit?.id).toBe("v1");
  expect(d?.phase).toBe("asking");
});

test("saved or idle states are not kept as drafts", () => {
  saveDraft(initialState("hi"));
  expect(loadDraft()).toBeNull();
});

test("confirmed_at is fixed once when the visit is confirmed, and survives in the draft", () => {
  let s = reduce(initialState("hi"), { type: "START" });
  s = reduce(s, { type: "SERVER_REPLY", reply: reply(next("ready_to_save")) });
  expect(s.visit?.confirmed_at).toBeTruthy();
  const stamped = s.visit!.confirmed_at;
  saveDraft(s);
  expect(loadDraft()?.visit?.confirmed_at).toBe(stamped);
  expect(reduce(s, { type: "SAVE" }).visit?.confirmed_at).toBe(stamped);
});

test("switching language does not delete another language's draft", () => {
  let s = reduce(initialState("hi"), { type: "START" });
  s = reduce(s, { type: "SERVER_REPLY", reply: reply(next("ask", "p")) });
  saveDraft(s);
  saveDraft(initialState("en")); // English flow mounts idle
  expect(loadDraft()?.lang).toBe("hi");
  saveDraft(initialState("hi")); // same-language reset still clears it
  expect(loadDraft()).toBeNull();
});

test("the read-back token goes back with the yes, also after asking again", () => {
  const readback = { ...next("readback"), readback_token: "T1" } as Next;
  const exp = expectingFor(readback, undefined);
  expect(exp).toEqual({ kind: "confirm", attempt: 0, readback: "T1" });
  expect(expectingFor(next("repeat"), exp)).toEqual({ kind: "confirm", attempt: 1, readback: "T1" });
});

test("the server's confirmation stamp is kept as it is, never re-stamped by the browser", () => {
  const stamped = { ...visit, confirmed_at: "2026-11-28T01:00:00.123456Z", confirmation_token: "C1" } as Visit;
  let s = reduce(initialState("hi"), { type: "START" });
  s = reduce(s, { type: "SERVER_REPLY", reply: { ...reply(next("ready_to_save")), visit: stamped } });
  expect(s.phase).toBe("saving");
  expect(s.visit?.confirmed_at).toBe("2026-11-28T01:00:00.123456Z");
  expect(s.visit?.confirmation_token).toBe("C1");
});
