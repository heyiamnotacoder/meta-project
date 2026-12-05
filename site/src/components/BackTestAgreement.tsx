import type {
  Agreement,
  Arm,
  ExtractionAgreement,
  ExtractionDisagreement,
  Rate,
  RobAgreement,
} from "../generated/benchmark";

const verdictLabels: Record<ExtractionDisagreement["verdict"], string> = {
  different_numbers: "different numbers",
  different_arms: "different arms",
  not_extracted: "not extracted",
  not_in_seed: "extracted, but the Seed has no data",
};

function formatRate({ agreed, total }: Rate | Agreement): string {
  if (total === 0) return "none to score";
  return `${agreed} of ${total} (${Math.round((100 * agreed) / total)}%)`;
}

function formatArms(arms: Arm[]): string {
  return arms.length === 0
    ? "no data"
    : arms.map((a) => `${a.treatment} ${a.events}/${a.total}`).join(", ");
}

function readable(text: string): string {
  const spaced = text.replace(/[_-]/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

/** How the pipeline's blind extraction and RoB 2 of the Seed's included studies compare with
 * the Seed's own data and judgements (ADR-0008). */
export function BackTestAgreement({
  extraction,
  rob,
}: {
  extraction: ExtractionAgreement;
  rob: RobAgreement;
}) {
  const robRows = [{ label: "Overall", agreement: rob.overall }].concat(
    rob.domains.map((d) => ({ label: readable(d.domain), agreement: d })),
  );
  return (
    <>
      <h4>Extraction agreement ({extraction.studies} studies extracted)</h4>
      <table aria-label="Extraction agreement">
        <thead>
          <tr>
            <th scope="col">Compared</th>
            <th scope="col">Same as the Seed (Treatment, events and total)</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Outcomes</th>
            <td>{formatRate(extraction.outcomes)}</td>
          </tr>
          <tr>
            <th scope="row">Arms</th>
            <td>{formatRate(extraction.arms)}</td>
          </tr>
        </tbody>
      </table>
      <details>
        <summary>
          {extraction.disagreements.length} differences,{" "}
          {extraction.notExtracted.length} studies not extracted
        </summary>
        <ul className="disagreements">
          {extraction.notExtracted.map((n) => (
            <li key={`not-${n.record}`}>
              <strong>Not extracted</strong> · {n.study} ({n.record}):{" "}
              {n.reason}
            </li>
          ))}
          {extraction.disagreements.map((d) => (
            <li key={`${d.record}-${d.outcome}`}>
              <strong>
                {d.study}, {d.outcome}: {verdictLabels[d.verdict]}
              </strong>
              <p>
                Seed: {formatArms(d.seed)}
                {d.seedNote && ` (${d.seedNote})`}
              </p>
              <p>
                Pipeline: {formatArms(d.pipeline)}
                {d.note && ` (${d.note})`}
              </p>
            </li>
          ))}
        </ul>
      </details>
      <h4>Risk of bias (RoB 2) agreement</h4>
      <table aria-label="RoB 2 agreement">
        <thead>
          <tr>
            <th scope="col">Judgement</th>
            <th scope="col">Same as the Seed</th>
            <th scope="col">Cohen's kappa</th>
          </tr>
        </thead>
        <tbody>
          {robRows.map((row) => (
            <tr key={row.label}>
              <th scope="row">{row.label}</th>
              <td>{formatRate(row.agreement)}</td>
              <td>
                {row.agreement.kappa === null
                  ? "not defined"
                  : row.agreement.kappa.toFixed(2)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <details>
        <summary>{rob.disagreements.length} RoB 2 differences</summary>
        <ul className="disagreements">
          {rob.disagreements.map((d) => (
            <li key={`${d.study}-${d.outcome}-${d.domain}`}>
              <strong>
                {d.study}, {d.outcome}, {readable(d.domain).toLowerCase()}
              </strong>
              <p>
                Seed {d.seed.replace("-", " ")}, pipeline{" "}
                {d.pipeline.replace("-", " ")}
                {d.support && `: ${d.support}`}
              </p>
            </li>
          ))}
        </ul>
      </details>
    </>
  );
}
