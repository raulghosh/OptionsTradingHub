import { displayName } from "./displayName";

it.each([
  ["CalendarSpreadsTrading", "Calendar Spreads Trading"],
  ["VolatilityArbitrage", "Volatility Arbitrage"],
  ["SPXTermStructure", "SPX Term Structure"],
  ["HARForecaster", "HAR Forecaster"],
  ["SPYDeltaHedge", "SPY Delta Hedge"],
])("%s -> %s", (id, name) => {
  expect(displayName(id)).toBe(name);
});
