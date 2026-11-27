// Confirmed visits are written here FIRST, then synced. Nothing is lost if the network drops.
import { type IDBPDatabase, openDB } from "idb";
import type { Visit } from "./types";

export type SyncState = "LOCAL_DRAFT" | "PENDING_SYNC" | "SYNCED" | "SYNC_FAILED";
export interface OutboxItem { id: string; visit: Visit; state: SyncState; error?: string; updated_at: string }

const DB = "bolo-asha";
const STORE = "outbox";
let dbp: Promise<IDBPDatabase> | null = null;

function db() {
  dbp ??= openDB(DB, 1, { upgrade: (d) => { d.createObjectStore(STORE, { keyPath: "id" }); } });
  return dbp;
}

function changed() {
  if (typeof window !== "undefined") window.dispatchEvent(new Event("bolo-outbox"));
}

export const outbox = {
  async put(visit: Visit, state: SyncState) {
    await (await db()).put(STORE, { id: visit.id, visit, state, updated_at: new Date().toISOString() } satisfies OutboxItem);
    changed();
  },
  async get(id: string): Promise<OutboxItem | undefined> {
    return (await db()).get(STORE, id);
  },
  async list(state?: SyncState): Promise<OutboxItem[]> {
    const all: OutboxItem[] = await (await db()).getAll(STORE);
    return state ? all.filter((i) => i.state === state) : all;
  },
  async setState(id: string, state: SyncState, error?: string) {
    const d = await db();
    const item: OutboxItem | undefined = await d.get(STORE, id);
    if (!item) return;
    await d.put(STORE, { ...item, state, error, updated_at: new Date().toISOString() });
    changed();
  },
};

export async function requestPersistentStorage() {
  try { await navigator.storage?.persist?.(); } catch { /* best effort */ }
}

/** test helper */
export async function _resetOutbox() {
  const d = await db();
  await d.clear(STORE);
}
