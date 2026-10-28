import { useToday } from "./api/client";
import { regimeLabel } from "./format";

export function Today() {
  const { data, error } = useToday();
  if (error) return <main className="today">{error.detail}</main>;
  if (!data) return <main className="today" aria-busy="true" />;
  return (
    <main className="today">
      <h1>{data.regime ? regimeLabel(data.regime.regime) : "No regime yet"}</h1>
    </main>
  );
}
