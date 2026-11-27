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
