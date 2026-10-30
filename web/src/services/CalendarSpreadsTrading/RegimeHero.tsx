import "./today.css";

import type { Regime, TermCurve } from "./api/types";
import { pct, playbookLine, regimeLabel } from "./format";
import { IvtsGauge } from "./IvtsGauge";
import { TermStructureChart } from "./TermStructureChart";

function signed(x: number | null, digits: number): string {
  if (x === null) return "unknown";
  return `${x > 0 ? "+" : ""}${x.toFixed(digits)}`;
}

type Props = {
  regime: Regime;
  curves: TermCurve[];
  /** The snapshot time the regime comes from, e.g. "12:30 ET"; empty when unknown. */
  asOf: string;
};

/** The one loud element: the regime word, set wide, beside the curve that produced it. */
export function RegimeHero({ regime, curves, asOf }: Props) {
  return (
    <section className="hero" aria-labelledby="regime">
      <div>
        <h1 className="regime" id="regime">
          {regimeLabel(regime.regime)}
        </h1>
        <p className="playbook">{playbookLine(regime.playbook)}</p>
        {regime.note && <p className="cap regime-note">{regime.note}</p>}
        <IvtsGauge ivts={regime.ivts} thresholds={regime.thresholds} />
        <dl className="facts">
          <dt>IVTS</dt>
          <dd>
            <span className="num">{regime.ivts.toFixed(3)}</span>{" "}
            <span className="cap">VIX ÷ VIX3M</span>
          </dd>
          <dt>Slope z</dt>
          <dd className="num">{signed(regime.slope_z, 1)}</dd>
          <dt>RV10</dt>
          <dd className="num">{pct(regime.rv10)}</dd>
          <dt>As of</dt>
          <dd>{asOf ? `${asOf} snapshot` : `data from ${regime.as_of}`}</dd>
        </dl>
      </div>
      <TermStructureChart curves={curves} />
    </section>
  );
}
