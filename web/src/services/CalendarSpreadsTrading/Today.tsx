import "./today.css";

import { useToday } from "./api/client";
import { et } from "./format";
import { RegimeHero } from "./RegimeHero";

export function Today() {
  const { data, error } = useToday();
  if (error) return <main className="today">{error.detail}</main>;
  if (!data) return <main className="today" aria-busy="true" />;
  return (
    <main className="today">
      {data.regime ? (
        <RegimeHero
          regime={data.regime}
          curves={data.curves}
          asOf={data.last_run ? et(data.last_run.ts) : ""}
        />
      ) : (
        <h1>No regime yet</h1>
      )}
    </main>
  );
}
