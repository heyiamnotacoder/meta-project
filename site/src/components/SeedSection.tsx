import type { Seed } from "../generated/snapshot";

/** The Seed Meta-analysis this one started from, what its licence lets the site show,
 * and how well its published pooled estimates are reproduced from its own data (#9). */
export function SeedSection({
  livingMetaAnalysis,
  seed,
  outcomeNames,
}: {
  livingMetaAnalysis: string;
  seed: Seed;
  outcomeNames: Record<string, string>;
}) {
  const headingId = `seed-${livingMetaAnalysis}`;
  return (
    <section className="seed" aria-labelledby={headingId}>
      <h3 id={headingId}>Seed Meta-analysis</h3>
      <p>
        {seed.citation}{" "}
        <a href={`https://doi.org/${seed.doi}`}>doi:{seed.doi}</a>
        {seed.pmid && <> · PMID {seed.pmid}</>}
      </p>
      <p className="meta">
        Searched up to {seed.lastSearch}. New trials will be added from that date once daily updates start.{" "}
        {seed.licence}
      </p>
      <table>
        <caption>Seed Reproduction. {seed.tolerance}</caption>
        <thead>
          <tr>
            <th scope="col">Outcome</th>
            <th scope="col">Published results reproduced</th>
            <th scope="col">Why the others differ</th>
          </tr>
        </thead>
        <tbody>
          {seed.reproduction.map((outcome) => (
            <tr key={outcome.outcomeId}>
              <th scope="row">
                {outcomeNames[outcome.outcomeId] ?? outcome.outcomeId}
              </th>
              <td>
                {outcome.notPublished
                  ? "Not published"
                  : `${outcome.matched} of ${outcome.total}`}
              </td>
              <td>{outcome.notPublished ?? outcome.trace ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
