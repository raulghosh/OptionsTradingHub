import type { CandidatesSummary as Summary } from "./api/types";
import { gateLabel, pct, shortDate } from "./format";
import { StatusMark } from "./StatusMark";

const SCANNER = "http://127.0.0.1:8501/Scanner";

/** "3 tradeable in SPX, 1 in XSP, 0 in SPY" */
function counts(byProduct: Record<string, number>): string {
  return Object.entries(byProduct)
    .map(([product, n], i) => (i === 0 ? `${n} tradeable in ${product}` : `${n} in ${product}`))
    .join(", ");
}

/** Is there anything worth opening? Tradeable rows first, as the API sorts them. */
export function CandidatesSummary({ summary }: { summary: Summary }) {
  return (
    <section aria-labelledby="cand-h">
      <h2 id="cand-h">Candidates</h2>
      <div className="panel">
        <div className="cand-head">
          <span className="num">{counts(summary.tradeable_by_product)}</span>
          <a href={SCANNER} title="Opens the Streamlit app">
            Open scanner
          </a>
        </div>
        {summary.top.length === 0 ? (
          <p className="empty">No candidates in the latest snapshot.</p>
        ) : (
          <div className="table-wrap">
            <table className="rows">
              <thead>
                <tr>
                  <th>Candidate</th>
                  <th className="r">Ratio</th>
                  <th className="r">IV front / back</th>
                  <th className="r">Debit</th>
                  <th className="r">Net θ</th>
                  <th className="r">Score</th>
                  <th>Gates</th>
                </tr>
              </thead>
              <tbody>
                {summary.top.map((c) => (
                  <tr key={`${c.product}-${c.side}-${c.strike}-${c.front_expiry}-${c.back_expiry}`}>
                    <td className="leg" data-label="Candidate">
                      {c.product} {c.side} {c.strike} {shortDate(c.front_expiry)} /{" "}
                      {shortDate(c.back_expiry)}
                    </td>
                    <td className="r" data-label="Ratio">
                      {c.ratio.toFixed(2)}
                    </td>
                    <td className="r" data-label="IV front / back">
                      {pct(c.iv1)} / {pct(c.iv2)}
                    </td>
                    <td className="r" data-label="Debit">
                      {c.debit_mid.toFixed(2)}
                    </td>
                    <td className="r" data-label="Net θ">
                      {c.net_theta.toFixed(2)}
                    </td>
                    <td className="r" data-label="Score">
                      {c.soft_score.toFixed(2)}
                    </td>
                    <td className="wrap" data-label="Gates">
                      {c.failed_gates.length === 0 ? (
                        <StatusMark level="good">all pass</StatusMark>
                      ) : (
                        c.failed_gates.map((g) => (
                          <span key={g} className="chip">
                            {gateLabel(g)}
                          </span>
                        ))
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      <p className="foot">Decision support only. Nothing on this page sends an order.</p>
    </section>
  );
}
