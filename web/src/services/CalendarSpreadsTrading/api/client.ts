import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, getJson, postJson } from "../../../platform/http";
import { emptyTodayFixture, todayFixture } from "../fixtures";
import type { LastRun, Today } from "./types";

const BASE = "/api/CalendarSpreadsTrading";
const TODAY_KEY = ["calscan", "today"] as const;

// `npm run dev:fixtures` serves the sample data instead of calling the API, so the UI can be
// tried with no Python process and no broker credentials. Add ?empty for a fresh install.
const FIXTURES = import.meta.env.VITE_FIXTURES === "1";

function fixtureToday(): Promise<Today> {
  const empty = new URLSearchParams(window.location.search).has("empty");
  return Promise.resolve(empty ? emptyTodayFixture : todayFixture);
}

function fixtureRun(): Promise<LastRun> {
  return new Promise((resolve) => setTimeout(() => resolve(todayFixture.last_run), 1500));
}

export function useToday() {
  return useQuery<Today, ApiError>({
    queryKey: TODAY_KEY,
    queryFn: FIXTURES ? fixtureToday : () => getJson<Today>(`${BASE}/today`),
    refetchInterval: 60_000,
  });
}

export function useRunSnapshot() {
  const queryClient = useQueryClient();
  return useMutation<LastRun, ApiError, void>({
    mutationFn: FIXTURES ? fixtureRun : () => postJson<LastRun>(`${BASE}/snapshot-runs`),
    onSettled: () => queryClient.invalidateQueries({ queryKey: TODAY_KEY }),
  });
}
