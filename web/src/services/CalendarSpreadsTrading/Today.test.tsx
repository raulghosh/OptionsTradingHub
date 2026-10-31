import { screen } from "@testing-library/react";

import { emptyTodayFixture, todayFixture } from "./fixtures";
import { renderToday, stubFetch, stubFetchReject } from "./testing";

const TODAY_URL = "/api/CalendarSpreadsTrading/today";

it("renders the four questions in order", async () => {
  stubFetch({ [TODAY_URL]: todayFixture });
  renderToday();
  const headings = await screen.findAllByRole("heading");
  expect(headings.map((h) => h.textContent)).toEqual([
    "Contango carry",
    "Last run",
    "Open positions",
    "Candidates",
  ]);
  expect(screen.getByText("Close or scale")).toBeInTheDocument();
  expect(
    screen.getByText("Decision support only. Nothing on this page sends an order."),
  ).toBeInTheDocument();
});

it("dates the hero's snapshot when it's from an earlier day", async () => {
  stubFetch({
    [TODAY_URL]: {
      ...todayFixture,
      last_run: { ...todayFixture.last_run, ts: "2026-10-27T19:30:00Z" },
    },
  });
  renderToday();
  expect(await screen.findByText("Tue Oct 27, 15:30 ET snapshot")).toBeInTheDocument();
});

it("leads the positions with the one that needs acting on", async () => {
  stubFetch({ [TODAY_URL]: todayFixture });
  renderToday();
  const rows = await screen.findAllByRole("row");
  const body = rows.filter((r) => r.closest("tbody") && r.textContent?.includes("#"));
  expect(body[0]).toHaveTextContent("#9");
  expect(body[1]).toHaveTextContent("#7");
});

it("shows the candidate counts and names failed gates", async () => {
  stubFetch({ [TODAY_URL]: todayFixture });
  renderToday();
  expect(await screen.findByText("3 tradeable in SPX, 1 in XSP, 0 in SPY")).toBeInTheDocument();
  expect(screen.getByText("forward var")).toBeInTheDocument();
  expect(screen.getAllByText("all pass")).toHaveLength(3);
});

it("guides the first run on an empty database", async () => {
  stubFetch({ [TODAY_URL]: emptyTodayFixture });
  renderToday();
  expect(await screen.findByText("No snapshot has run yet.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Run snapshot now" })).toBeEnabled();
  expect(screen.getByText("No open positions. Record one from the Scanner.")).toBeInTheDocument();
});

it("says when a position has no mark yet", async () => {
  const [first] = todayFixture.positions;
  stubFetch({ [TODAY_URL]: { ...todayFixture, positions: [{ ...first, mark: null }] } });
  renderToday();
  expect(
    await screen.findByText("Not marked yet: it will be on the next snapshot."),
  ).toBeInTheDocument();
});

it("explains an unreachable API", async () => {
  stubFetchReject();
  renderToday();
  expect(
    await screen.findByText(/Can't reach the Calendar Spreads Trading API/),
  ).toBeInTheDocument();
});
