import type { IncludedStudy, RobDomains, RobJudgement, RobLevel } from "../generated/snapshot";

const DOMAINS: { key: keyof RobDomains; short: string; name: string }[] = [
  { key: "randomisation", short: "D1", name: "Randomisation process" },
  { key: "deviationsFromIntervention", short: "D2", name: "Deviations from the intended interventions" },
  { key: "missingOutcomeData", short: "D3", name: "Missing outcome data" },
  { key: "outcomeMeasurement", short: "D4", name: "Measurement of the outcome" },
  { key: "selectionOfReportedResult", short: "D5", name: "Selection of the reported result" },
];

export const robLabel: Record<RobLevel, string> = { low: "Low", "some-concerns": "Some concerns", high: "High" };

/** Each Included Study's RoB 2 judgement, and whether the Seed or the pipeline made it (story 8). */
export function RiskOfBias({ studies }: { studies: IncludedStudy[] }) {
  if (!studies.some((s) => s.rob)) return null;
  return (
    <section className="rob" aria-labelledby="rob-heading">
      <h3 id="rob-heading">Risk of bias</h3>
      <div className="league-scroll">
        <table className="league">
          <caption>Risk of bias (RoB 2) of each Included Study</caption>
          <thead>
            <tr>
              <td />
              {DOMAINS.map((d) => (
                <th key={d.key} scope="col" title={d.name}>
                  <abbr title={d.name}>{d.short}</abbr>
                </th>
              ))}
              <th scope="col">Overall</th>
              <th scope="col">Judged by</th>
            </tr>
          </thead>
          <tbody>
            {studies.map((study) => (
              <tr key={study.id}>
                <th scope="row">{study.label}</th>
                {study.rob ? (
                  <>
                    {DOMAINS.map((d) => level(d.key, study.rob?.domains?.[d.key]))}
                    {level("overall", study.rob.overall)}
                    <td>{judgedBy(study.rob)}</td>
                  </>
                ) : (
                  <>
                    <td colSpan={DOMAINS.length + 1} className="rob-none">
                      Not yet assessed
                    </td>
                    <td>–</td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function level(key: string, value: RobLevel | undefined) {
  if (!value) return <td key={key}>–</td>;
  return (
    <td key={key} className={`rob-${value}`}>
      {robLabel[value]}
    </td>
  );
}

function judgedBy(rob: RobJudgement): string {
  if (rob.assessedBy === "seed") return "Seed";
  return `Pipeline ${rob.pipelineVersion ?? ""}${rob.assessedOn ? `, ${rob.assessedOn}` : ""}`;
}
