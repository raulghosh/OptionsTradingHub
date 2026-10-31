// Test helpers: a fetch stub keyed by URL, and the Today page / last-run panel mounted with a
// fresh query client (no retries, so errors surface at once).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ComponentProps, ReactNode } from "react";
import { MemoryRouter } from "react-router";

import { useRunSnapshot } from "./api/client";
import { todayFixture } from "./fixtures";
import { LastRunPanel } from "./LastRunPanel";
import { Today } from "./Today";

type Route = unknown | [status: number, body: unknown];

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** Answer each URL with its body (200) or a [status, body] pair; anything else is a 404. */
export function stubFetch(routes: Record<string, Route>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const route = routes[url];
      if (route === undefined) return json(404, { detail: "Not Found" });
      if (Array.isArray(route) && typeof route[0] === "number") return json(route[0], route[1]);
      return json(200, route);
    }),
  );
}

/** The API process isn't running: every request fails at the network level. */
export function stubFetchReject() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }),
  );
}

/** `url` never answers, so a mutation against it stays pending. */
export function stubFetchPending(url: string) {
  vi.stubGlobal(
    "fetch",
    vi.fn((requested: string) =>
      requested === url ? new Promise<Response>(() => {}) : Promise.resolve(json(404, {})),
    ),
  );
}

function Providers({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={client}>
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>
  );
}

export function renderToday() {
  return render(
    <Providers>
      <Today />
    </Providers>,
  );
}

type PanelProps = Omit<ComponentProps<typeof LastRunPanel>, "mutation">;

const PANEL_DEFAULTS: PanelProps = {
  run: todayFixture.last_run,
  freshness: todayFixture.freshness,
  credentials: todayFixture.credentials,
  nextRun: "15:30 ET",
  now: todayFixture.trading_day.now,
};

function Panel(props: PanelProps) {
  return <LastRunPanel {...props} mutation={useRunSnapshot()} />;
}

export function renderPanel(overrides: Partial<PanelProps> = {}) {
  return render(
    <Providers>
      <Panel {...PANEL_DEFAULTS} {...overrides} />
    </Providers>,
  );
}
