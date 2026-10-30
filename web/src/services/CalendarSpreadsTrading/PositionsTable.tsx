import type { PositionRow } from "./api/types";
import { actionLabel, actionStatus, pct, shortDate, type StatusLevel } from "./format";
import { StatusMark } from "./StatusMark";

// Rows needing action first; unmarked rows last. Stable within a level.
const RANK: Record<StatusLevel, number> = { critical: 0, serious: 1, warning: 2, good: 3 };
const rank = (p: PositionRow) => (p.mark ? RANK[actionStatus(p.mark.action)] : 4);

function Leg({ p }: { p: PositionRow }) {
  return (
    <>
      #{p.id} {p.product} {p.side} {p.strike} {shortDate(p.front_expiry)} /{" "}
      {shortDate(p.back_expiry)}{" "}
      <span className="cap">
        {p.contracts}×, {p.playbook}
      </span>
    </>
  );
}

/** Do my open positions need anything? The exit-tree action leads each row. */
export function PositionsTable({ rows }: { rows: PositionRow[] }) {
  return (
    <section aria-labelledby="pos-h">
      <h2 id="pos-h">Open positions</h2>
      {rows.length === 0 ? (
        <p className="panel empty">No open positions. Record one from the Scanner.</p>
      ) : (
        <div className="panel table-wrap">
          <table className="rows">
            <thead>
              <tr>
                <th>Exit tree</th>
                <th>Position</th>
                <th className="r">P&amp;L</th>
                <th className="r">Distance</th>
                <th className="r">Front DTE</th>
                <th>Why</th>
              </tr>
            </thead>
            <tbody>
              {[...rows]
                .sort((a, b) => rank(a) - rank(b))
                .map((p) => {
                  const m = p.mark;
                  if (!m) {
                    return (
                      <tr key={p.id}>
                        <td className="wrap cap" data-label="Exit tree">
                          Not marked yet: it will be on the next snapshot.
                        </td>
                        <td className="leg" data-label="Position">
                          <Leg p={p} />
                        </td>
                        <td colSpan={4} className="unmarked" />
                      </tr>
                    );
                  }
                  return (
                    <tr key={p.id} className={m.action === "HOLD" ? undefined : "act"}>
                      <td data-label="Exit tree">
                        <StatusMark level={actionStatus(m.action)}>{actionLabel(m.action)}</StatusMark>
                      </td>
                      <td className="leg" data-label="Position">
                        <Leg p={p} />
                      </td>
                      <td className="r" data-label="P&L">
                        {pct(m.pnl_pct, 1, { signed: true })}
                      </td>
                      <td className="r" data-label="Distance">
                        {m.dist_sigma.toFixed(2)}σ
                      </td>
                      <td className="r" data-label="Front DTE">
                        {m.dte1}
                      </td>
                      <td className="wrap" data-label="Why">
                        {m.reason}
                      </td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
