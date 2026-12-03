import type { BackTest, BenchmarkResults, Disagreement, Rate, RecordVerdict } from "../generated/benchmark";

const stages = [
  { key: "triage", label: "Triage (title and abstract)" },
  { key: "eligibility", label: "Eligibility (of records passing triage)" },
  { key: "overall", label: "Overall, search included" },
] as const;

const decisionLabels: Record<RecordVerdict["decision"], string> = {
  excluded_at_triage: "excluded at triage",
  excluded_at_eligibility: "excluded at eligibility",
  uncertain: "held for a human",
  included: "included",
};

function formatRate({ agreed, total }: Rate): string {
  if (total === 0) return "none to score";
  return `${agreed} of ${total} (${Math.round((100 * agreed) / total)}%)`;
}

/** Benchmark results, one block per back-test and Pipeline Version (ADR-0006). */
export function BenchmarkSection({ results }: { results: BenchmarkResults }) {
  return (
    <section aria-labelledby="benchmark" className="benchmark">
      <h2 id="benchmark">Benchmark</h2>
      <p className="meta">
        How the automation's screening compares with each Seed's own decisions, run blind on a
        past stretch of the Seed's search.
      </p>
      {results.backTests.map((backTest) => (
        <BackTestResult key={`${backTest.livingMetaAnalysis.id}-${backTest.pipelineVersion.label}`} backTest={backTest} />
      ))}
    </section>
  );
}

function BackTestResult({ backTest }: { backTest: BackTest }) {
  const { sensitivity, specificity } = backTest.screening;
  return (
    <article className="back-test">
      <h3>
        {backTest.livingMetaAnalysis.title}: back-test against {backTest.seed}
      </h3>
      <p className="meta">
        Blind from {backTest.asOf} to {backTest.through} · {backTest.recordsScreened} records screened,{" "}
        {backTest.recordsHeldForHuman} held for a human (counted as kept) · ran {backTest.ranOn}
        <br />
        Pipeline version: {backTest.pipelineVersion.label}
      </p>
      <table>
        <thead>
          <tr>
            <th scope="col">Stage</th>
            <th scope="col">Sensitivity (Seed's included studies kept)</th>
            <th scope="col">Specificity (other records excluded)</th>
          </tr>
        </thead>
        <tbody>
          {stages.map((stage) => (
            <tr key={stage.key}>
              <th scope="row">{stage.label}</th>
              <td>{formatRate(sensitivity[stage.key])}</td>
              <td>{formatRate(specificity[stage.key])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <details>
        <summary>{backTest.disagreements.length} disagreements with the Seed</summary>
        <ul className="disagreements">
          {backTest.disagreements.map((d) => (
            <li key={`${d.kind}-${d.study}-${d.records[0]?.id}`}>
              <DisagreementText disagreement={d} />
            </li>
          ))}
        </ul>
      </details>
    </article>
  );
}

function DisagreementText({ disagreement: d }: { disagreement: Disagreement }) {
  const name = d.study ?? d.records[0]?.title ?? "Unnamed record";
  const heading =
    d.kind === "missed_included_study"
      ? `${name}: included by the Seed, lost at ${d.stage}`
      : `${name}: kept by the automation, not included by the Seed`;
  return (
    <>
      <strong>{heading}</strong>
      {d.seedReason && <span className="seed-reason"> · Seed's reason: {d.seedReason}</span>}
      {d.records.length === 0 ? (
        <p>The search did not find it.</p>
      ) : (
        d.records.map((r) => (
          <p key={r.id}>
            {r.id}, {decisionLabels[r.decision]}: {r.reason}
          </p>
        ))
      )}
    </>
  );
}
