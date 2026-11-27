import { NetworkError, ServerError, putVisit } from "./api";
import { outbox } from "./outbox";
import type { Visit } from "./types";

type Put = (v: Visit) => Promise<{ visit: Visit; created: boolean; is_complete: boolean }>;
let running: Promise<{ synced: number; failed: number; pending: number }> | null = null;

/** Send every PENDING_SYNC visit. Idempotent: the server upserts by the client UUID. */
export function flush(put: Put = putVisit) {
  running ??= (async () => {
    let synced = 0, failed = 0, pending = 0;
    const tried = new Set<string>();
    // keep going until nothing new is pending: visits saved while this flush runs are sent too
    for (let batch = await outbox.list("PENDING_SYNC"); batch.some((i) => !tried.has(i.id)); batch = await outbox.list("PENDING_SYNC"))
    for (const item of batch.filter((i) => !tried.has(i.id))) {
      tried.add(item.id);
      try {
        await put(item.visit);
        await outbox.setState(item.id, "SYNCED");
        synced++;
      } catch (e) {
        if (e instanceof ServerError && e.status >= 400 && e.status < 500) {
          await outbox.setState(item.id, "SYNC_FAILED", e.message);
          failed++;
        } else {
          pending++; // network or 5xx: keep it and try again later
        }
      }
    }
    return { synced, failed, pending };
  })().finally(() => { running = null; });
  return running;
}

let delay = 2000;
let timer: ReturnType<typeof setTimeout> | null = null;

/** Flush now, and keep retrying with backoff (2 s → 60 s) while records are pending. */
export async function syncSoon() {
  if (timer) { clearTimeout(timer); timer = null; }
  const r = await flush();
  if (r.pending > 0) {
    timer = setTimeout(syncQuietly, delay);
    delay = Math.min(delay * 2, 60_000);
  } else {
    delay = 2000;
  }
  return r;
}

/** Background sync must never crash the app (e.g. IndexedDB unavailable in some private modes). */
function syncQuietly() {
  syncSoon().catch(() => {});
}

export function startBackgroundSync() {
  window.addEventListener("online", () => { delay = 2000; syncQuietly(); });
  syncQuietly();
}

export { NetworkError };
