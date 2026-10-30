import { scaleLinear } from "d3-scale";

import type { Regime } from "./api/types";
import { useMeasure } from "./useMeasure";

type Thresholds = Regime["thresholds"];

const DOMAIN: [number, number] = [0.8, 1.1];
const MAX_WIDTH = 320;
const HEIGHT = 52;
const BAR_Y = 18;
const BAR_H = 6;
const GAP = 2; // surface gap between the three bands

const f2 = (x: number) => x.toFixed(2);

/** Where IVTS sits, in the regime engine's own boundaries (calscan.domain.regime). */
export function ivtsZone(ivts: number, t: Thresholds): string {
  if (ivts >= t.backwardation_strong) {
    return `in strong backwardation (at or above ${f2(t.backwardation_strong)})`;
  }
  if (ivts >= t.backwardation) return `in backwardation (at or above ${f2(t.backwardation)})`;
  if (ivts <= t.carry_max) return `inside the carry zone (at or below ${f2(t.carry_max)})`;
  return `in the transition band (between ${f2(t.carry_max)} and ${f2(t.backwardation)})`;
}

/** IVTS on the diverging carry → backwardation scale: zone names above, thresholds below. */
export function IvtsGauge({ ivts, thresholds: t }: { ivts: number; thresholds: Thresholds }) {
  const [ref, { width: measured }] = useMeasure<HTMLDivElement>();
  const width = Math.min(measured || MAX_WIDTH, MAX_WIDTH);
  const x = scaleLinear().domain(DOMAIN).range([0, width]).clamp(true);
  const carryEnd = x(t.carry_max);
  const backwStart = x(t.backwardation);
  const marker = x(ivts);

  return (
    <div
      ref={ref}
      className="gauge"
      role="img"
      aria-label={`IVTS ${ivts.toFixed(3)}, ${ivtsZone(ivts, t)}`}
    >
      <svg width={width} height={HEIGHT} aria-hidden="true">
        <text x={0} y={10}>
          carry
        </text>
        <text x={(carryEnd + backwStart) / 2} y={10} textAnchor="middle">
          transition
        </text>
        <text x={width} y={10} textAnchor="end">
          backwardation
        </text>
        <rect x={0} y={BAR_Y} width={carryEnd - GAP / 2} height={BAR_H} rx={3} fill="var(--carry)" />
        <rect
          x={carryEnd + GAP / 2}
          y={BAR_Y}
          width={backwStart - carryEnd - GAP}
          height={BAR_H}
          fill="var(--mid)"
        />
        <rect
          x={backwStart + GAP / 2}
          y={BAR_Y}
          width={width - backwStart - GAP / 2}
          height={BAR_H}
          rx={3}
          fill="var(--backw)"
        />
        <path d={`M${marker} ${BAR_Y - 2} l-5 -6 h10 z`} fill="var(--ink)" />
        {[t.carry_max, t.backwardation, t.backwardation_strong].map((v) => (
          <text key={v} x={x(v)} y={42} textAnchor="middle">
            {f2(v)}
          </text>
        ))}
      </svg>
    </div>
  );
}
