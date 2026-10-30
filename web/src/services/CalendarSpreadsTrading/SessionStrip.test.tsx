import { render, screen } from "@testing-library/react";

import { todayFixture } from "./fixtures";
import { SessionStrip } from "./SessionStrip";

const day = todayFixture.trading_day;

it("describes each scheduled snapshot and the time now", () => {
  render(<SessionStrip day={day} />);
  expect(
    screen.getByLabelText("Today's scheduled snapshots: 09:45 ran, 12:30 ran, 15:30 due. Now 14:10 ET."),
  ).toBeInTheDocument();
});

it("ticks the time now on the session line", () => {
  const { container } = render(<SessionStrip day={day} />);
  // 14:10 ET is 280 of the session's 390 minutes
  expect(container.querySelector<HTMLElement>(".now")?.style.left).toBe("71.8%");
});

it("marks a missed snapshot in red", () => {
  const { container } = render(
    <SessionStrip day={{ ...day, slots: [{ time_et: "09:45", state: "missed" }] }} />,
  );
  expect(screen.getByLabelText(/09:45 missed/)).toBeInTheDocument();
  expect(container.querySelector(".run.missed")).not.toBeNull();
});

it("says the market is closed on a non-trading day", () => {
  render(<SessionStrip day={{ ...day, is_trading_day: false, slots: [] }} />);
  expect(screen.getByText("Market closed today")).toBeInTheDocument();
});
