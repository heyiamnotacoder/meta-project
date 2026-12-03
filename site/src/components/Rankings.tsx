import type { Ranking } from "../generated/snapshot";

const explanation = {
  "P-score": "P-score: the mean certainty that a Treatment is better than each other one.",
  SUCRA: "SUCRA: the surface under the cumulative ranking curve.",
} as const;

/** Treatments from best to worst, with each score from 0% to 100%. */
export function Rankings({ ranking, name }: { ranking: Ranking; name: (id: string) => string }) {
  return (
    <figure className="rankings" aria-label={`Rankings by ${ranking.method}`}>
      <figcaption>{explanation[ranking.method]}</figcaption>
      <ol className="ranking-rows">
        {ranking.scores.map((s) => (
          <li key={s.treatment} className="ranking-row">
            <span className="ranking-name">{name(s.treatment)}</span>
            <span className="ranking-bar" aria-hidden="true">
              <span style={{ width: `${s.score * 100}%` }} />
            </span>
            <span className="ranking-value">{Math.round(s.score * 100)}%</span>
          </li>
        ))}
      </ol>
    </figure>
  );
}
