// The service registry. Display names are derived from ids (displayName.ts), never listed here.
export type ServiceEntry = {
  id: string;
  mandate: string;
  /** Where the service's UI starts; null while the service has no UI yet. */
  path: string | null;
};

export const SERVICES: ServiceEntry[] = [
  {
    id: "CalendarSpreadsTrading",
    mandate: "Decision support. Never places orders.",
    path: "/CalendarSpreadsTrading/today",
  },
  {
    id: "VolatilityArbitrage",
    mandate: "Harvests the variance risk premium on SPX/SPY.",
    path: null,
  },
];
