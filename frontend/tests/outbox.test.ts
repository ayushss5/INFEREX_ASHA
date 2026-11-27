import "fake-indexeddb/auto";
import { beforeEach, expect, test } from "vitest";
import { NetworkError, ServerError } from "../src/lib/api";
import { _resetOutbox, outbox } from "../src/lib/outbox";
import { flush } from "../src/lib/sync";
import type { Visit } from "../src/lib/types";

const visit = (id = "v1") => ({ id, worker_id: "w", language: "hi", confirmed_at: "2026-11-27T10:00:00Z" }) as unknown as Visit;

beforeEach(async () => { await _resetOutbox(); });

test("save while offline keeps the record pending (Review Focus 3)", async () => {
  await outbox.put(visit(), "PENDING_SYNC");
  const r = await flush(async () => { throw new NetworkError("offline"); });
  expect(r).toEqual({ synced: 0, failed: 0, pending: 1 });
  expect((await outbox.get("v1"))?.state).toBe("PENDING_SYNC");
});

test("flush after recovery marks it synced", async () => {
  await outbox.put(visit(), "PENDING_SYNC");
  await flush(async () => { throw new NetworkError("offline"); });
  const r = await flush(async (v) => ({ visit: v, created: true, is_complete: true }));
  expect(r.synced).toBe(1);
  expect((await outbox.get("v1"))?.state).toBe("SYNCED");
});

test("lost response then retry gives exactly one server record (Review Focus 4)", async () => {
  const server = new Map<string, Visit>();
  let first = true;
  const put = async (v: Visit) => {
    const created = !server.has(v.id);
    server.set(v.id, v);
    if (first) { first = false; throw new NetworkError("response lost"); }
    return { visit: v, created, is_complete: true };
  };
  await outbox.put(visit(), "PENDING_SYNC");
  await flush(put);
  const r = await flush(put);
  expect(r.synced).toBe(1);
  expect(server.size).toBe(1);
  expect((await outbox.get("v1"))?.state).toBe("SYNCED");
});

test("server rejection marks SYNC_FAILED with the reason", async () => {
  await outbox.put(visit(), "PENDING_SYNC");
  const r = await flush(async () => { throw new ServerError(409, "a different visit with this id already exists"); });
  expect(r.failed).toBe(1);
  const item = await outbox.get("v1");
  expect(item?.state).toBe("SYNC_FAILED");
  expect(item?.error).toContain("different visit");
});

test("saving the same visit twice keeps one outbox entry", async () => {
  await Promise.all([outbox.put(visit(), "PENDING_SYNC"), outbox.put(visit(), "PENDING_SYNC")]);
  expect((await outbox.list()).length).toBe(1);
});

test("synced records are not sent again", async () => {
  await outbox.put(visit(), "SYNCED");
  let calls = 0;
  await flush(async (v) => { calls++; return { visit: v, created: false, is_complete: true }; });
  expect(calls).toBe(0);
});

test("a visit queued while a flush is running is still sent by that flush", async () => {
  await outbox.put(visit("a"), "PENDING_SYNC");
  const sent: string[] = [];
  const r = await flush(async (v) => {
    sent.push(v.id);
    if (v.id === "a") await outbox.put(visit("b"), "PENDING_SYNC"); // saved mid-flush
    return { visit: v, created: true, is_complete: true };
  });
  expect(sent.sort()).toEqual(["a", "b"]);
  expect(r.synced).toBe(2);
  expect((await outbox.get("b"))?.state).toBe("SYNCED");
});
