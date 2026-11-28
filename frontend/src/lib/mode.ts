// Live is the normal mode: the worker's own voice or typing, real services, real records.
// Demo (scripted sample lines, sample data) only when someone explicitly chooses it: never as a silent fallback.
export type AppMode = "live" | "demo";

/** A fresh page opens in live mode unless the URL explicitly requests demo mode. */
export function initialMode(search = typeof location === "undefined" ? "" : location.search): AppMode {
  return new URLSearchParams(search).get("demo") === "1" ? "demo" : "live";
}
