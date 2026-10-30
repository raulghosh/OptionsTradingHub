import "./service.css";

import type { TradingDay } from "./api/types";
import { useToday } from "./api/client";
import { et } from "./format";

// The 09:30–16:00 ET cash session, in minutes after midnight.
const OPEN = 9 * 60 + 30;
const CLOSE = 16 * 60;

/** "14:10" or "14:10 ET" → minutes after midnight. */
function minutes(hhmm: string): number {
  const [h = 0, m = 0] = hhmm.slice(0, 5).split(":").map(Number);
  return h * 60 + m;
}

function left(mins: number): string {
  return `${(((mins - OPEN) / (CLOSE - OPEN)) * 100).toFixed(1)}%`;
}

/** Today's scheduled snapshots on the session timeline: quiet ink dots, red only when missed. */
export function SessionStrip({ day }: { day: TradingDay }) {
  if (!day.is_trading_day) {
    return <span className="session session-closed">Market closed today</span>;
  }
  const now = et(day.now);
  const nowMins = minutes(now);
  const label =
    `Today's scheduled snapshots: ${day.slots.map((s) => `${s.time_et} ${s.state}`).join(", ")}.` +
    ` Now ${now}.`;
  return (
    <div className="session" role="img" aria-label={label}>
      <span className="num">09:30</span>
      <div className="strip">
        {day.slots.map((s) => (
          <span
            key={s.time_et}
            className={`run ${s.state}`}
            style={{ left: left(minutes(s.time_et)) }}
            title={`${s.time_et} ET, ${s.state}`}
          />
        ))}
        {nowMins >= OPEN && nowMins <= CLOSE && (
          <span className="now" style={{ left: left(nowMins) }} title={`Now, ${now}`} />
        )}
      </div>
      <span className="num">16:00 ET</span>
    </div>
  );
}

/** The strip fed from the Today query, for the hub bar. Renders nothing until data arrives. */
export function LiveSessionStrip() {
  const { data } = useToday();
  return data ? <SessionStrip day={data.trading_day} /> : null;
}
