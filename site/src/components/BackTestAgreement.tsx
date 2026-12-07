import type {
  DataRow,
  ExtractionAgreement,
  ExtractionDisagreement,
  RobAgreement,
} from "../generated/benchmark";
import { formatRate } from "./labels";

const verdictLabels: Record<ExtractionDisagreement["verdict"], string> = {
  different_numbers: "different numbers",
  different_arms: "different arms",
  different_kind: "different kind of data",
  not_extracted: "not extracted",
  not_in_reference: "extracted, but the Seed has no data",
};

function formatRow(row: DataRow): string {
  if ("events" in row) return `${row.treatment} ${row.events}/${row.total}`;
  if ("mean" in row)
    return `${row.treatment} mean ${row.mean} (SD ${row.sd}, n ${row.total})`;
  return `${row.treatment} vs ${row.versus} ${row.estimate} (SE ${row.standardError})`;
}

function formatRows(rows: DataRow[]): string {
  return rows.length === 0 ? "no data" : rows.map(formatRow).join(", ");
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
            <th scope="col">Same as the Seed (Treatments and numbers)</th>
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
                Seed: {formatRows(d.reference)}
                {d.referenceNote && ` (${d.referenceNote})`}
              </p>
              <p>
                Pipeline: {formatRows(d.pipeline)}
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
                Seed {d.reference.replace("-", " ")}, pipeline{" "}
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
