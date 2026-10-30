import type { ReactNode } from "react";

import type { StatusLevel } from "./format";

// A distinct shape per level, so status never rests on colour alone.
const GLYPH: Record<StatusLevel, string> = { good: "✓", warning: "!", serious: "!", critical: "✕" };

/** Status colour + shape + word. */
export function StatusMark({ level, children }: { level: StatusLevel; children: ReactNode }) {
  return (
    <span className={`status s-${level}`}>
      <i aria-hidden="true">
        <b>{GLYPH[level]}</b>
      </i>
      <span>{children}</span>
    </span>
  );
}
