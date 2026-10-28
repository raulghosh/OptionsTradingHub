import { useToday } from "./api/client";
import { regimeLabel } from "./format";

/** This service's one line on the hub landing page. */
export function LandingStatus() {
  const { data, error } = useToday();
  if (error) return <span className="cap">The API isn't running.</span>;
  if (!data) return null;
  const tradeable = Object.values(data.candidates.tradeable_by_product).reduce((a, b) => a + b, 0);
  const regime = data.regime ? regimeLabel(data.regime.regime) : "No regime yet";
  const positions = data.positions.length;
  return (
    <span>
      {regime}, {positions} open {positions === 1 ? "position" : "positions"}, {tradeable}{" "}
      tradeable
    </span>
  );
}
