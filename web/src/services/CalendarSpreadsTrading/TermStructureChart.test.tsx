import { fireEvent, render, screen, within } from "@testing-library/react";

import { todayFixture } from "./fixtures";
import { spreadLabels, TermStructureChart } from "./TermStructureChart";

it("draws one line per curve, direct-labelled, with a table view", () => {
  const { container } = render(<TermStructureChart curves={todayFixture.curves} />);
  expect(container.querySelectorAll("path.series")).toHaveLength(3);
  expect(screen.getByText("today")).toBeInTheDocument();
  expect(screen.getByRole("table", { name: "VIX term structure" })).toBeInTheDocument();
});

it("shows all three values for a tenor when focused from the keyboard", () => {
  render(<TermStructureChart curves={todayFixture.curves} />);
  fireEvent.focus(screen.getByRole("img", { name: /VIX term structure/ }));
  const tip = screen.getByRole("status");
  expect(within(tip).getByText("9-day")).toBeInTheDocument();
  expect(within(tip).getByText("15.2")).toBeInTheDocument();
  expect(within(tip).getByText("17.8")).toBeInTheDocument();
  fireEvent.keyDown(screen.getByRole("img", { name: /VIX term structure/ }), { key: "ArrowRight" });
  expect(within(tip).getByText("30-day")).toBeInTheDocument();
});

it("says so when there is no history yet", () => {
  render(<TermStructureChart curves={[]} />);
  expect(screen.getByText(/No term-structure history yet/)).toBeInTheDocument();
});

it("keeps right-end labels at least 14px apart", () => {
  expect(spreadLabels([40, 45, 70], 14, 0, 200)).toEqual([40, 54, 70]);
  // pushed past the bottom, the stack shifts back up
  expect(spreadLabels([195, 198], 14, 0, 200)).toEqual([186, 200]);
});
