import type { Model, Outcome } from "../generated/snapshot";
import { intervalLabel } from "./labels";
import { logScale, type LogScale } from "./logScale";

const PLOT_WIDTH = 320;
const ROW_HEIGHT = 28;

type ForestPlotOutcome = Pick<
  Outcome,
  "name" | "effectMeasure" | "interval" | "studyCount" | "reference" | "estimates"
> & { model: Model };

/** Each Treatment's estimate vs the reference, on a log axis with the null line at 1. */
export function ForestPlot({ outcome }: { outcome: ForestPlotOutcome }) {
  const scale = logScale(
    outcome.estimates.flatMap((e) => [e.lower, e.upper]),
    PLOT_WIDTH,
  );
  const interval = intervalLabel[outcome.interval];

  return (
    <figure className="forest" aria-label={`${outcome.name}: ${outcome.effectMeasure} vs ${outcome.reference.name}`}>
      <figcaption>
        {outcome.name}: {outcome.effectMeasure} vs {outcome.reference.name} ({interval},{" "}
        {outcome.model.effects} effects, {outcome.studyCount} studies)
      </figcaption>
      <ul className="forest-rows">
        {outcome.estimates.map((e) => (
          <li key={e.treatment.id} className="forest-row">
            <span className="forest-name">{e.treatment.name}</span>
            <span className="visually-hidden">: </span>
            <svg width={PLOT_WIDTH} height={ROW_HEIGHT} aria-hidden="true" className="forest-svg">
              <line className="null-line" x1={scale.x(1)} x2={scale.x(1)} y1={0} y2={ROW_HEIGHT} />
              <line
                className="interval"
                x1={scale.x(e.lower)}
                x2={scale.x(e.upper)}
                y1={ROW_HEIGHT / 2}
                y2={ROW_HEIGHT / 2}
              />
              <rect
                className="point"
                x={scale.x(e.estimate) - 5}
                y={ROW_HEIGHT / 2 - 5}
                width={10}
                height={10}
              />
            </svg>
            <span className="forest-value">
              {outcome.effectMeasure} {formatRatio(e.estimate)} ({interval} {formatRatio(e.lower)} to {formatRatio(e.upper)})
            </span>
          </li>
        ))}
      </ul>
      <Axis scale={scale} />
    </figure>
  );
}

function Axis({ scale }: { scale: LogScale }) {
  return (
    <div className="forest-axis" aria-hidden="true">
      <svg width={PLOT_WIDTH} height={36}>
        <line className="axis-line" x1={0} x2={PLOT_WIDTH} y1={1} y2={1} />
        {scale.ticks.map((tick) => (
          <g key={tick} transform={`translate(${scale.x(tick)},0)`}>
            <line className="axis-line" y1={1} y2={6} />
            <text y={18} textAnchor="middle">
              {tick}
            </text>
          </g>
        ))}
        <text x={scale.x(1) - 6} y={33} textAnchor="end">
          ← Lower odds than reference
        </text>
        <text x={scale.x(1) + 6} y={33} textAnchor="start">
          Higher odds than reference →
        </text>
      </svg>
    </div>
  );
}

const formatRatio = (value: number) => value.toFixed(2);
