import { scaleLinear, scaleLog } from "d3-scale";
import { line } from "d3-shape";
import { useState, type KeyboardEvent, type PointerEvent } from "react";

import type { TermCurve } from "./api/types";
import { useMeasure } from "./useMeasure";

const FALLBACK_WIDTH = 560;
const HEIGHT = 262;
const M = { top: 16, right: 72, bottom: 30, left: 40 };
const LABEL_GAP = 14;

// Colour follows the curve, not its position, so a missing curve never repaints the others.
const COLOUR: Record<string, string> = {
  today: "var(--curve-0)",
  "5d ago": "var(--curve-5)",
  "20d ago": "var(--curve-20)",
};

type Point = TermCurve["points"][number];

const TENOR_WORDS: Record<string, string> = { d: "day", m: "month", y: "year" };

/** "9d" → "9-day", "3m" → "3-month". */
function tenorName(tenor: string): string {
  const unit = TENOR_WORDS[tenor.slice(-1)];
  return unit ? `${tenor.slice(0, -1)}-${unit}` : tenor;
}

function sentenceCase(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

const level = (v: number | null | undefined) => (v === null || v === undefined ? "unknown" : v.toFixed(1));

/** Nudge label y positions (sorted top to bottom) apart by at least `gap`, inside [top, bottom]. */
export function spreadLabels(ys: number[], gap: number, top: number, bottom: number): number[] {
  const out = [...ys];
  for (let i = 1; i < out.length; i++) out[i] = Math.max(out[i]!, out[i - 1]! + gap);
  const overflow = (out.at(-1) ?? bottom) - bottom;
  if (overflow > 0) for (let i = 0; i < out.length; i++) out[i] = out[i]! - overflow;
  if (out[0] !== undefined && out[0] < top) {
    const under = top - out[0];
    for (let i = 0; i < out.length; i++) out[i] = out[i]! + under;
  }
  return out;
}

/** Today, 5 and 20 trading days ago on a log-days axis, with a crosshair and a table view. */
export function TermStructureChart({ curves }: { curves: TermCurve[] }) {
  const [ref, { width: measured }] = useMeasure<HTMLElement>();
  const [active, setActive] = useState<number | null>(null);

  if (curves.length === 0) {
    return (
      <figure className="chart" ref={ref}>
        <figcaption className="chart-title">VIX term structure</figcaption>
        <p className="cap">No term-structure history yet. It fills in after the first snapshot.</p>
      </figure>
    );
  }

  const width = measured || FALLBACK_WIDTH;
  const tenors = curves[0]!.points;
  const levels = curves.flatMap((c) => c.points.map((p) => p.level)).filter((v) => v !== null);
  const x = scaleLog()
    .domain([tenors[0]!.days, tenors.at(-1)!.days])
    .range([M.left, width - M.right]);
  const yMin = Math.floor(Math.min(...levels)) - 1;
  const yMax = Math.ceil(Math.max(...levels)) + 1;
  const y = scaleLinear()
    .domain([yMin, yMax])
    .range([HEIGHT - M.bottom, M.top]);
  const gridValues: number[] = [];
  for (let v = Math.ceil(yMin / 2) * 2; v <= yMax; v += 2) gridValues.push(v);

  const path = line<Point>()
    .defined((p) => p.level !== null)
    .x((p) => x(p.days))
    .y((p) => y(p.level ?? 0));

  // Direct labels at each curve's last known point, spread so they never overlap.
  const ends = curves
    .flatMap((c) => {
      const last = [...c.points].reverse().find((p) => p.level !== null);
      return last ? [{ label: c.label, y: y(last.level!) }] : [];
    })
    .sort((a, b) => a.y - b.y);
  const labelYs = spreadLabels(
    ends.map((e) => e.y),
    LABEL_GAP,
    M.top,
    HEIGHT - M.bottom,
  );

  const today = curves.find((c) => c.label === "today");
  const summary = today
    ? ` Today: ${today.points.map((p) => `${tenorName(p.tenor)} ${level(p.level)}`).join(", ")}.`
    : "";

  const onPointerMove = (e: PointerEvent<SVGSVGElement>) => {
    const px = e.clientX - e.currentTarget.getBoundingClientRect().left;
    let nearest = 0;
    tenors.forEach((t, i) => {
      if (Math.abs(x(t.days) - px) < Math.abs(x(tenors[nearest]!.days) - px)) nearest = i;
    });
    setActive(nearest);
  };
  const onKeyDown = (e: KeyboardEvent<SVGSVGElement>) => {
    if (e.key === "ArrowRight") setActive((a) => Math.min((a ?? -1) + 1, tenors.length - 1));
    if (e.key === "ArrowLeft") setActive((a) => Math.max((a ?? 1) - 1, 0));
  };
  const activeTenor = active === null ? null : tenors[active];
  const tipLeft = activeTenor ? Math.min(x(activeTenor.days) + 12, width - 170) : 0;

  return (
    <figure className="chart" ref={ref}>
      <figcaption className="chart-title">VIX term structure</figcaption>
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={`VIX term structure, ${curves.map((c) => c.label).join(", ")}.${summary}`}
        tabIndex={0}
        onPointerMove={onPointerMove}
        onPointerLeave={() => setActive(null)}
        onFocus={() => setActive((a) => a ?? 0)}
        onBlur={() => setActive(null)}
        onKeyDown={onKeyDown}
      >
        <g className="grid">
          {gridValues.map((v) => (
            <line key={v} x1={M.left} x2={width - M.right} y1={y(v)} y2={y(v)} />
          ))}
        </g>
        <g className="axis">
          {gridValues.map((v) => (
            <text key={v} x={M.left - 8} y={y(v) + 4} textAnchor="end">
              {v}
            </text>
          ))}
          {tenors.map((t) => (
            <text key={t.tenor} x={x(t.days)} y={HEIGHT - 8} textAnchor="middle">
              {t.tenor}
            </text>
          ))}
        </g>
        <line
          className="baseline"
          x1={M.left}
          x2={width - M.right}
          y1={HEIGHT - M.bottom}
          y2={HEIGHT - M.bottom}
        />
        {[...curves].reverse().map((c) => (
          <path
            // keyed by date so a new snapshot remounts the line and replays the draw-in
            key={`${c.label}-${c.date}`}
            className={c.label === "today" ? "series today" : "series"}
            d={path(c.points) ?? ""}
            stroke={COLOUR[c.label] ?? "var(--ink-2)"}
            pathLength={1}
          />
        ))}
        {today?.points
          .filter((p) => p.level !== null)
          .map((p) => (
            <circle
              key={p.tenor}
              className="dot"
              cx={x(p.days)}
              cy={y(p.level!)}
              r={4.5}
              fill="var(--curve-0)"
            />
          ))}
        {ends.map((e, i) => (
          <text
            key={e.label}
            className="lab"
            x={width - M.right + 10}
            y={labelYs[i]! + 4}
            fontWeight={e.label === "today" ? 600 : undefined}
          >
            {e.label}
          </text>
        ))}
        {activeTenor && (
          <line
            className="xhair"
            x1={x(activeTenor.days)}
            x2={x(activeTenor.days)}
            y1={M.top}
            y2={HEIGHT - M.bottom}
          />
        )}
      </svg>
      <div className="tip" role="status" hidden={!activeTenor} style={{ left: tipLeft, top: 56 }}>
        {activeTenor && (
          <>
            <b>{tenorName(activeTenor.tenor)}</b>
            <table>
              <tbody>
                {curves.map((c) => (
                  <tr key={c.label}>
                    <td>
                      <span className="sw" style={{ background: COLOUR[c.label] }} />
                      {c.label}
                    </td>
                    <td>{level(c.points[active!]?.level)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </div>
      {/* wrapped: a table ignores the 1px box and would widen the page on a phone */}
      <div className="visually-hidden">
        <table>
          <caption>VIX term structure</caption>
          <thead>
            <tr>
              <th scope="col">Tenor</th>
              {curves.map((c) => (
                <th key={c.label} scope="col">
                  {sentenceCase(c.label)} ({c.date})
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tenors.map((t, i) => (
              <tr key={t.tenor}>
                <th scope="row">{tenorName(t.tenor)}</th>
                {curves.map((c) => (
                  <td key={c.label}>{level(c.points[i]?.level)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}
