import { render, screen } from "@testing-library/react";

import { todayFixture } from "./fixtures";
import { RegimeHero } from "./RegimeHero";

const regime = todayFixture.regime;

it("leads with the regime word, its playbook and where IVTS sits", () => {
  render(<RegimeHero regime={regime} curves={todayFixture.curves} asOf="12:30 ET" />);
  expect(screen.getByRole("heading", { level: 1, name: "Contango carry" })).toBeInTheDocument();
  expect(screen.getByText("Playbook A")).toBeInTheDocument();
  expect(screen.getByRole("img", { name: /IVTS 0\.882, inside the carry zone/ })).toBeInTheDocument();
  expect(screen.getByText("12:30 ET snapshot")).toBeInTheDocument();
});

it("says unknown for inputs the API could not compute", () => {
  render(<RegimeHero regime={{ ...regime, rv10: null, slope_z: null }} curves={[]} asOf="" />);
  expect(screen.getAllByText("unknown")).toHaveLength(2);
});

it("names the zone when IVTS is in backwardation", () => {
  render(<RegimeHero regime={{ ...regime, ivts: 1.02 }} curves={[]} asOf="" />);
  expect(
    screen.getByRole("img", { name: "IVTS 1.020, in backwardation (at or above 1.00)" }),
  ).toBeInTheDocument();
});
