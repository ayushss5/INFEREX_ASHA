import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import { AppRoutes } from "../src/App";

test("renders app root", () => {
  render(<MemoryRouter><AppRoutes /></MemoryRouter>);
  expect(screen.getByText(/Bolo ASHA/)).toBeTruthy();
});

test("renders supervisor route", () => {
  render(<MemoryRouter initialEntries={["/supervisor"]}><AppRoutes /></MemoryRouter>);
  expect(screen.getByText(/Supervisor/)).toBeTruthy();
});
