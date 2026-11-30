import { afterEach, expect, test, vi } from "vitest";
import { NetworkError, ServerError, request } from "../src/lib/api";

afterEach(() => vi.unstubAllGlobals());

test("returns parsed JSON", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ ok: true }), { status: 200 })));
  expect(await request("/api/health")).toEqual({ ok: true });
});

test("server error carries status and detail", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "nope" }), { status: 409 })));
  await expect(request("/api/x")).rejects.toMatchObject({ name: "ServerError", status: 409, message: "nope" });
});

test("fetch failure is a NetworkError", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
  await expect(request("/api/x")).rejects.toBeInstanceOf(NetworkError);
});

test("timeout is a NetworkError", async () => {
  vi.stubGlobal("fetch", vi.fn((_url: string, init: RequestInit) => new Promise((_, reject) => {
    init.signal!.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
  })));
  await expect(request("/api/x", {}, 10)).rejects.toBeInstanceOf(NetworkError);
});

test("ServerError is exported", () => {
  expect(new ServerError(500, "x").status).toBe(500);
});

test("conversation turns wait longer than the backend's 30 s Gemma limit", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", vi.fn((_url: string, init: RequestInit) => new Promise((_, reject) => {
    init.signal!.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
  })));
  const { sendTurn } = await import("../src/lib/api");
  let outcome: unknown = "pending";
  const done = sendTurn("hi", "w", { kind: "start", transcript: "x" }).then(() => { outcome = "resolved"; }, (e) => { outcome = e; });
  await vi.advanceTimersByTimeAsync(35_000);
  expect(outcome).toBe("pending"); // still waiting for Gemma (or the backend's own fallback)
  await vi.advanceTimersByTimeAsync(15_000);
  await done;
  expect(outcome).toBeInstanceOf(NetworkError);
  vi.useRealTimers();
});

test("how the worker gave each utterance travels to the server with it", async () => {
  const bodies: Record<string, unknown>[] = [];
  vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
    bodies.push(JSON.parse(init.body as string));
    return new Response(JSON.stringify({}), { status: 200 });
  }));
  const { sendTurn } = await import("../src/lib/api");
  const visit = { id: "v" } as never;
  await sendTurn("hi", "w", { kind: "start", transcript: "आज…", source: "live" });
  await sendTurn("hi", "w", { kind: "turn", transcript: "सात साल", source: "typed" }, visit, { kind: "answer", path: "p", attempt: 0 });
  expect(bodies.map((b) => b.source)).toEqual(["live", "typed"]);
});

test("fictional cloud consent is explicit, and scripted demo suppresses it", async () => {
  const bodies: Record<string, unknown>[] = [];
  vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
    bodies.push(JSON.parse(init.body as string));
    return new Response("{}", { status: 200 });
  }));
  const { sendTurn } = await import("../src/lib/api");
  const input = { kind: "start", transcript: "I visited two houses." } as const;
  await sendTurn("en", "w", input);
  await sendTurn("en", "w", input, undefined, undefined, false, true);
  await sendTurn("en", "w", input, undefined, undefined, true, true);
  expect(bodies.map((body) => body.cloud_consent)).toEqual([undefined, true, undefined]);
  expect(bodies[2].demo).toBe(true);
});
