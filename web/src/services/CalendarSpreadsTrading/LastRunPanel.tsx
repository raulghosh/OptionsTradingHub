import type { UseMutationResult } from "@tanstack/react-query";

import type { ApiError } from "../../platform/http";
import type { Credentials, Freshness, LastRun } from "./api/types";
import { et } from "./format";
import { StatusMark } from "./StatusMark";

type Props = {
  run: LastRun | null;
  freshness: Freshness[];
  credentials: Credentials;
  /** The next scheduled snapshot, e.g. "15:30 ET"; empty when none is left today. */
  nextRun: string;
  /** The API's clock, so runs from an earlier day carry their date. */
  now: string;
  mutation: UseMutationResult<LastRun, ApiError, void>;
};

/** What an API failure means for the person looking at the page. */
export function apiErrorMessage(error: ApiError) {
  if (error.status === 0) {
    return (
      <>
        Can't reach the Calendar Spreads Trading API. Start it with{" "}
        <code>uv run python -m calscan.api.serve</code>.
      </>
    );
  }
  if (error.status === 409) return "A snapshot is already running.";
  return error.detail;
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

function RunSummary({ run, now }: { run: LastRun; now: string }) {
  const failed = run.steps.filter((s) => !s.ok);
  if (failed.length === 0) {
    return (
      <StatusMark level="good">
        {et(run.ts, now)}, all {run.steps.length} steps ok
      </StatusMark>
    );
  }
  return (
    <div>
      <StatusMark level="serious">
        {et(run.ts, now)}, {failed.length} of {run.steps.length} steps failed
      </StatusMark>
      <ul className="failed-steps">
        {failed.map((s) => (
          <li key={s.name}>
            <b>{s.name}</b> <span>{s.detail}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function CredentialNotes({ credentials: c }: { credentials: Credentials }) {
  const age = c.schwab_token_age_days;
  const life = c.schwab_token_lifetime_days;
  return (
    <>
      {age === null || age >= life ? (
        <StatusMark level="critical">
          Schwab isn't signed in. Run <code>uv run python scripts/schwab_login.py</code>, then
          refresh.
        </StatusMark>
      ) : age >= life - 1 ? (
        <StatusMark level="warning">
          Schwab token expires in about {plural(Math.max(1, Math.round(life - age)), "day")}. Run{" "}
          <code>scripts/schwab_login.py</code>.
        </StatusMark>
      ) : (
        <span className="cap">Schwab token {age.toFixed(1)} days old</span>
      )}
      {!c.alpaca_keys_present && (
        <StatusMark level="critical">
          Alpaca keys aren't set, so there's no SPY history or SPY chain.
        </StatusMark>
      )}
    </>
  );
}

/** Is the data current, and can I make it current? */
export function LastRunPanel({ run, freshness, credentials, nextRun, now, mutation }: Props) {
  return (
    <section aria-labelledby="run-h">
      <h2 id="run-h">Last run</h2>
      <div className="panel">
        <div className="run-row">
          {run ? <RunSummary run={run} now={now} /> : <span>No snapshot has run yet.</span>}
          {nextRun && <span className="cap">Next run {nextRun}</span>}
          <button
            className="btn"
            type="button"
            disabled={mutation.isPending}
            onClick={() => mutation.mutate()}
          >
            {mutation.isPending ? "Running snapshot…" : "Run snapshot now"}
          </button>
        </div>
        {run?.stale && run.expected_run && (
          <p className="run-note">
            <StatusMark level="warning">
              The {et(run.expected_run, now)} run hasn't happened. Is the schedule installed and the Mac
              awake?
            </StatusMark>
          </p>
        )}
        {mutation.error && (
          <p className="run-note" role="alert">
            {apiErrorMessage(mutation.error)}
          </p>
        )}
        {run && run.alerts.length > 0 && (
          <ul className="run-note alerts">
            {run.alerts.map((a) => (
              <li key={a}>
                <StatusMark level="warning">{a}</StatusMark>
              </li>
            ))}
          </ul>
        )}
        <div className="fresh" aria-label="Data freshness">
          {freshness.map((f) => (
            <StatusMark key={f.source} level={f.fresh ? "good" : "warning"}>
              {f.fresh ? f.source : `${f.source}: ${f.note || "not fresh"}`}
            </StatusMark>
          ))}
          <CredentialNotes credentials={credentials} />
        </div>
      </div>
    </section>
  );
}
