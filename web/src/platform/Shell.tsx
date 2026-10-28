import "./shell.css";

import type { ReactNode } from "react";
import { Link } from "react-router";

import { displayName } from "./displayName";

type Props = {
  /** The service whose pages are showing; omitted on the landing page. */
  serviceId?: string;
  /** Service-owned content for the right end of the hub bar. */
  headerExtra?: ReactNode;
  children: ReactNode;
};

export function Shell({ serviceId, headerExtra, children }: Props) {
  return (
    <>
      <header className="hub">
        <Link className="hub-mark" to="/">
          Options Trading Hub
        </Link>
        {serviceId && (
          <span className="hub-service">
            <span aria-hidden="true">/ </span>
            <b>{displayName(serviceId)}</b>
          </span>
        )}
        {headerExtra && <div className="hub-extra">{headerExtra}</div>}
      </header>
      {children}
    </>
  );
}
