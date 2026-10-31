import "./today.css";

import { useRunSnapshot, useToday } from "./api/client";
import { CandidatesSummary } from "./CandidatesSummary";
import { et } from "./format";
import { apiErrorMessage, LastRunPanel } from "./LastRunPanel";
import { PositionsTable } from "./PositionsTable";
import { RegimeHero } from "./RegimeHero";

/** One column in the order of the four questions: regime, data health, positions, candidates. */
export function Today() {
  const { data, error } = useToday();
  const runSnapshot = useRunSnapshot();

  if (error) {
    return (
      <main className="today">
        <p className="panel empty" role="alert">
          {apiErrorMessage(error)}
        </p>
      </main>
    );
  }
  if (!data) return <main className="today" aria-busy="true" />;

  const due = data.trading_day.slots.find((s) => s.state === "due");
  return (
    <main className="today">
      {data.regime ? (
        <RegimeHero
          regime={data.regime}
          curves={data.curves}
          asOf={data.last_run ? et(data.last_run.ts, data.trading_day.now) : ""}
        />
      ) : (
        <section className="hero hero-empty">
          <div>
            <h1 className="regime">No regime yet</h1>
            <p className="cap">It appears after the first snapshot. Run one below.</p>
          </div>
        </section>
      )}
      <LastRunPanel
        run={data.last_run}
        freshness={data.freshness}
        credentials={data.credentials}
        nextRun={due ? `${due.time_et} ET` : ""}
        now={data.trading_day.now}
        mutation={runSnapshot}
      />
      <PositionsTable rows={data.positions} />
      <CandidatesSummary summary={data.candidates} />
    </main>
  );
}
