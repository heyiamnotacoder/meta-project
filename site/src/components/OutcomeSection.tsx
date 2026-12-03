import type { Outcome } from "../generated/snapshot";
import { ForestPlot } from "./ForestPlot";
import { LeagueTable } from "./LeagueTable";
import { NetworkDiagram } from "./NetworkDiagram";
import { Rankings } from "./Rankings";

/** Everything the site shows for one Outcome. */
export function OutcomeSection({ outcome, headingId }: { outcome: Outcome; headingId: string }) {
  const names = new Map(outcome.network.treatments.map((t) => [t.treatment.id, t.treatment.name]));
  const name = (id: string) => names.get(id) ?? id;

  return (
    <section className="outcome" aria-labelledby={headingId}>
      <h3 id={headingId}>{outcome.name}</h3>
      <p className="meta">{heterogeneity(outcome)}</p>
      <NetworkDiagram network={outcome.network} outcomeName={outcome.name} />
      <ForestPlot outcome={outcome} />
      <Rankings ranking={outcome.ranking} name={name} />
      <LeagueTable
        league={outcome.league}
        order={outcome.ranking.scores.map((s) => s.treatment)}
        name={name}
        effectMeasure={outcome.effectMeasure}
        interval={outcome.interval}
      />
    </section>
  );
}

function heterogeneity(outcome: Outcome): string {
  const parts = [`τ² = ${outcome.model.tau2.toFixed(3)}`];
  if (outcome.model.i2 !== null) parts.push(`I² = ${Math.round(outcome.model.i2 * 100)}%`);
  return `${outcome.model.effects} effects model, ${parts.join(", ")}`;
}
