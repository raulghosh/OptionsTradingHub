import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { LastRun } from "./api/types";
import { todayFixture } from "./fixtures";
import { renderPanel, stubFetch, stubFetchPending, stubFetchReject } from "./testing";

const RUN_URL = "/api/CalendarSpreadsTrading/snapshot-runs";
const run = todayFixture.last_run;
const credentials = todayFixture.credentials;

it("summarises an ok run and the next one", () => {
  renderPanel();
  expect(screen.getByText("12:30 ET, all 7 steps ok")).toBeInTheDocument();
  expect(screen.getByText("Next run 15:30 ET")).toBeInTheDocument();
  expect(screen.getByText("Schwab token 3.1 days old")).toBeInTheDocument();
});

it("lists the failed steps of a failed run", () => {
  const steps: LastRun["steps"] = [...run.steps];
  steps[3] = { name: "chain:SPX", ok: false, detail: "OAuthError: invalid_grant" };
  renderPanel({ run: { ...run, ok: false, steps } });
  expect(screen.getByText("12:30 ET, 1 of 7 steps failed")).toBeInTheDocument();
  expect(screen.getByText("OAuthError: invalid_grant")).toBeInTheDocument();
});

it("asks about the schedule when a run is overdue", () => {
  renderPanel({ run: { ...run, stale: true, expected_run: "2026-10-28T19:30:00Z" } });
  expect(
    screen.getByText(
      "The 15:30 ET run hasn't happened. Is the schedule installed and the Mac awake?",
    ),
  ).toBeInTheDocument();
});

it("dates runs from an earlier day so the page can't contradict itself", () => {
  renderPanel({
    now: "2026-11-03T14:00:00Z", // Tuesday, after a weekend with the Mac asleep
    run: { ...run, ts: "2026-10-29T19:30:00Z", stale: true, expected_run: "2026-10-30T19:30:00Z" },
  });
  expect(screen.getByText("Thu Oct 29, 15:30 ET, all 7 steps ok")).toBeInTheDocument();
  expect(screen.getByText(/^The Fri Oct 30, 15:30 ET run hasn't happened\./)).toBeInTheDocument();
});

it("warns before the Schwab token expires", () => {
  renderPanel({ credentials: { ...credentials, schwab_token_age_days: 6.2 } });
  expect(screen.getByText(/Schwab token expires in about 1 day\. Run/)).toBeInTheDocument();
});

it("says when Schwab isn't signed in and Alpaca keys are missing", () => {
  renderPanel({
    credentials: { ...credentials, schwab_token_age_days: null, alpaca_keys_present: false },
  });
  expect(screen.getByText(/Schwab isn't signed in\. Run/)).toBeInTheDocument();
  expect(
    screen.getByText("Alpaca keys aren't set, so there's no SPY history or SPY chain."),
  ).toBeInTheDocument();
});

it("disables the button while running and reports 409", async () => {
  stubFetch({ [RUN_URL]: [409, { detail: "A snapshot is already running." }] });
  renderPanel();
  await userEvent.click(screen.getByRole("button", { name: "Run snapshot now" }));
  expect(await screen.findByText("A snapshot is already running.")).toBeInTheDocument();
});

it("button is disabled while the mutation is pending", async () => {
  stubFetchPending(RUN_URL);
  renderPanel();
  await userEvent.click(screen.getByRole("button", { name: "Run snapshot now" }));
  expect(screen.getByRole("button", { name: /Running snapshot/ })).toBeDisabled();
});

it("explains an unreachable API when the run can't start", async () => {
  stubFetchReject();
  renderPanel();
  await userEvent.click(screen.getByRole("button", { name: "Run snapshot now" }));
  expect(
    await screen.findByText(/Can't reach the Calendar Spreads Trading API/),
  ).toBeInTheDocument();
});
