import type { ReactNode } from "react";
import { Link } from "react-router";

import { displayName } from "./displayName";
import { SERVICES } from "./services";
import { Shell } from "./Shell";

type Props = {
  /** A live one-line status per service id, supplied by each service. */
  statusFor: Record<string, ReactNode>;
};

export function Landing({ statusFor }: Props) {
  return (
    <Shell>
      <main className="landing">
        <h1 className="landing-title">Services</h1>
        <ul className="landing-list">
          {SERVICES.map((service) => (
            <li key={service.id} className="landing-row">
              <h2 className="landing-name">
                {service.path ? (
                  <Link to={service.path}>{displayName(service.id)}</Link>
                ) : (
                  <span>{displayName(service.id)}</span>
                )}
              </h2>
              <p className="landing-mandate">{service.mandate}</p>
              <p className="landing-status">
                {service.path
                  ? (statusFor[service.id] ?? null)
                  : "Foundations only — no live data yet"}
              </p>
            </li>
          ))}
        </ul>
      </main>
    </Shell>
  );
}
