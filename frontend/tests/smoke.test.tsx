import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import { AppRoutes } from "../src/App";

test("renders app root", async () => {
  render(<MemoryRouter><AppRoutes /></MemoryRouter>);
  expect(await screen.findByText(/Bolo ASHA/)).toBeTruthy(); // no server in jsdom → readable error, not a blank screen
});

test("renders supervisor route", () => {
  render(<MemoryRouter initialEntries={["/supervisor"]}><AppRoutes /></MemoryRouter>);
  expect(screen.getByText(/Supervisor/)).toBeTruthy();
});
