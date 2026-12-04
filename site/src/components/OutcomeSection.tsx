import type { Model, Outcome } from "../generated/snapshot";
import { CertaintyTable } from "./CertaintyTable";
import { ForestPlot } from "./ForestPlot";
import { LeagueTable } from "./LeagueTable";
import { NetworkDiagram } from "./NetworkDiagram";
import { NotPooledStudies } from "./NotPooledStudies";
import { Rankings } from "./Rankings";
import { RiskOfBias } from "./RiskOfBias";

/** Everything the site shows for one Outcome. */
export function OutcomeSection({ outcome, headingId }: { outcome: Outcome; headingId: string }) {
  const names = new Map(outcome.network.treatments.map((t) => [t.treatment.id, t.treatment.name]));
  const name = (id: string) => names.get(id) ?? id;
  const { model, ranking } = outcome;

  return (
    <section className="outcome" aria-labelledby={headingId}>
      <h3 id={headingId}>{outcome.name}</h3>
      <p className="meta">
        {model
          ? heterogeneity(model)
          : `No pooled estimate yet: no Included Study has usable data that connects to ${outcome.reference.name}.`}
      </p>
      <NetworkDiagram network={outcome.network} outcomeName={outcome.name} />
      {model && ranking && (
        <>
          <ForestPlot outcome={{ ...outcome, model }} />
          <Rankings ranking={ranking} name={name} />
          <LeagueTable
            league={outcome.league}
            order={ranking.scores.map((s) => s.treatment)}
            name={name}
            effectMeasure={outcome.effectMeasure}
            interval={outcome.interval}
          />
          <CertaintyTable certainty={outcome.certainty ?? []} name={name} outcomeName={outcome.name} />
          <RiskOfBias studies={outcome.riskOfBias ?? []} outcomeName={outcome.name} />
        </>
      )}
      <NotPooledStudies studies={outcome.notPooled} outcomeName={outcome.name} />
    </section>
  );
}

function heterogeneity(model: Model): string {
  const parts = [`τ² = ${model.tau2.toFixed(3)}`];
  if (model.i2 !== null) parts.push(`I² = ${Math.round(model.i2 * 100)}%`);
  return `${model.effects} effects model, ${parts.join(", ")}`;
}
