import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";

import { Landing } from "./Landing";

it("lists every service by display name, linking those that have a UI", () => {
  render(
    <MemoryRouter>
      <Landing statusFor={{ CalendarSpreadsTrading: "Contango carry" }} />
    </MemoryRouter>,
  );
  expect(screen.getByRole("link", { name: "Calendar Spreads Trading" })).toHaveAttribute(
    "href",
    "/CalendarSpreadsTrading/today",
  );
  expect(screen.getByText("Contango carry")).toBeInTheDocument();
  expect(screen.getByText("Volatility Arbitrage")).not.toHaveAttribute("href");
  expect(screen.getByText("Foundations only — no live data yet")).toBeInTheDocument();
  expect(screen.queryByText("CalendarSpreadsTrading")).toBeNull(); // never a raw id
});
