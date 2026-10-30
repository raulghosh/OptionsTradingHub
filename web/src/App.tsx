// The one file that wires services into the hub: platform/ never imports a service, and
// services never import each other (eslint.config.js).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import { Landing } from "./platform/Landing";
import { LandingStatus } from "./services/CalendarSpreadsTrading/LandingStatus";
import { ServiceLayout } from "./services/CalendarSpreadsTrading/ServiceLayout";
import { LiveSessionStrip } from "./services/CalendarSpreadsTrading/SessionStrip";
import { Today } from "./services/CalendarSpreadsTrading/Today";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: true } },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route
            path="/"
            element={<Landing statusFor={{ CalendarSpreadsTrading: <LandingStatus /> }} />}
          />
          <Route path="/CalendarSpreadsTrading" element={<ServiceLayout headerExtra={<LiveSessionStrip />} />}>
            <Route index element={<Navigate to="today" replace />} />
            <Route path="today" element={<Today />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
