import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import * as api from "../src/lib/api";
import type { Capabilities } from "../src/lib/types";
import { SupervisorPage } from "../src/supervisor/SupervisorPage";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const caps = (storage: Capabilities["storage"]) => ({ mode: "demo", stt: { provider: "scripted", live: false },
  extraction: { provider: "rules", live: false }, tts: { provider: "prerecorded", live: false }, external_audio: false,
  languages: [], storage }) as Capabilities;

function show(c: Capabilities) {
  vi.spyOn(api, "getCapabilities").mockResolvedValue(c);
  vi.spyOn(api, "listWorkers").mockResolvedValue([]);
  vi.spyOn(api, "listVisits").mockResolvedValue([]);
  render(<MemoryRouter><SupervisorPage /></MemoryRouter>);
}

test("supervisor sees that records are in Supabase", async () => {
  show(caps({ backend: "postgres", provider: "supabase", fallback: false, detail: null }));
  expect(await screen.findByText(/Records stored in Supabase \(PostgreSQL\)/)).toBeTruthy();
});

test("supervisor is warned when the database fell back to local storage", async () => {
  show(caps({ backend: "sqlite", provider: "sqlite", fallback: true, detail: "Supabase was unavailable at startup" }));
  expect(await screen.findByText(/Supabase was unavailable at startup/)).toBeTruthy();
  expect(screen.queryByText(/Records stored in Supabase/)).toBeNull();
});
