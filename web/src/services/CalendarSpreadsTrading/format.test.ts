import {
  actionLabel,
  actionStatus,
  et,
  gateLabel,
  pct,
  playbookLine,
  regimeLabel,
  shortDate,
} from "./format";

it("turns regime codes into sentence-case words", () => {
  expect(regimeLabel("CONTANGO_CARRY")).toBe("Contango carry");
  expect(regimeLabel("BACKWARDATION_STRONG")).toBe("Backwardation strong");
});

it("names the playbook, or says to stand aside", () => {
  expect(playbookLine("A")).toBe("Playbook A");
  expect(playbookLine("NONE")).toBe("No playbook: stand aside");
});

it("labels exit-tree actions and maps them to status levels", () => {
  expect(actionLabel("CLOSE_OR_SCALE")).toBe("Close or scale");
  expect(actionLabel("WING_OR_REDUCE")).toBe("Wing or reduce");
  expect(
    (["HOLD", "HEDGE", "WING_OR_REDUCE", "CLOSE_OR_SCALE", "CLOSE"] as const).map(actionStatus),
  ).toEqual(["good", "warning", "warning", "serious", "critical"]);
});

it("formats percentages, signed on request, unknown for null", () => {
  expect(pct(0.274, 1, { signed: true })).toBe("+27.4%");
  expect(pct(-0.05, 1, { signed: true })).toBe("-5.0%");
  expect(pct(0.159)).toBe("15.9%");
  expect(pct(null)).toBe("unknown");
});

it("shows UTC timestamps as Eastern time", () => {
  expect(et("2026-10-28T16:30:00+00:00")).toBe("12:30 ET");
  expect(et("2026-12-01T14:45:00Z")).toBe("09:45 ET"); // EST after the clocks change
});

it("dates an Eastern time that isn't on today's Eastern date", () => {
  const monday = "2026-11-02T14:00:00Z"; // 09:00 ET
  expect(et("2026-10-30T19:30:00Z", monday)).toBe("Fri Oct 30, 15:30 ET");
  expect(et("2026-11-02T14:45:00Z", monday)).toBe("09:45 ET");
  // Compared on Eastern dates, not UTC: 22:00 ET Oct 28 is already Oct 29 in UTC.
  expect(et("2026-10-28T19:30:00Z", "2026-10-29T02:00:00Z")).toBe("15:30 ET");
});

it("names the six scanner gates in plain words", () => {
  expect(gateLabel("rv10_below_front_iv")).toBe("RV10 below front IV");
  expect(gateLabel("open_interest")).toBe("open interest");
  expect(gateLabel("forward_var")).toBe("forward var");
  expect(gateLabel("debit_within_nav")).toBe("debit within NAV");
  expect(gateLabel("ex_dividend")).toBe("ex-dividend");
  expect(gateLabel("some_new_gate")).toBe("some new gate");
});

it("shows expiries as month and day, without a time-zone shift", () => {
  expect(shortDate("2026-11-27")).toBe("Nov 27");
  expect(shortDate("2027-01-01")).toBe("Jan 1");
});
