import "./service.css";

import type { ReactNode } from "react";
import { NavLink, Outlet } from "react-router";

import { Shell } from "../../platform/Shell";

const STREAMLIT = "http://127.0.0.1:8501";

// Pages not rebuilt in React yet open their Streamlit version (phase 1 of the migration).
const STREAMLIT_TABS: [label: string, page: string][] = [
  ["Regime", "Regime"],
  ["Scanner", "Scanner"],
  ["Positions", "Positions"],
  ["Journal", "Journal"],
  ["Sigma", "Sigma_Calculator"],
];

export function ServiceLayout({ headerExtra }: { headerExtra?: ReactNode }) {
  return (
    <Shell serviceId="CalendarSpreadsTrading" headerExtra={headerExtra}>
      <nav className="tabs" aria-label="Calendar Spreads Trading">
        <NavLink to="today">Today</NavLink>
        {STREAMLIT_TABS.map(([label, page]) => (
          <a key={page} href={`${STREAMLIT}/${page}`} title="Opens the Streamlit app">
            {label}
          </a>
        ))}
      </nav>
      <Outlet />
    </Shell>
  );
}
