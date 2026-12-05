import type { RobLevel, StudyRob } from "../generated/snapshot";

type Domain = StudyRob["domains"][number]["domain"];

const DOMAINS: { key: Domain; short: string; name: string }[] = [
  { key: "randomisation", short: "D1", name: "Randomisation process" },
  { key: "period_and_carryover", short: "DS", name: "Period and carryover effects (crossover trials)" },
  { key: "deviations_from_intended_interventions", short: "D2", name: "Deviations from the intended interventions" },
  { key: "missing_outcome_data", short: "D3", name: "Missing outcome data" },
  { key: "measurement_of_the_outcome", short: "D4", name: "Measurement of the outcome" },
  { key: "selection_of_the_reported_result", short: "D5", name: "Selection of the reported result" },
];

export const robLabel: Record<RobLevel, string> = { low: "Low", "some-concerns": "Some concerns", high: "High" };

/** Each study's RoB 2 judgement for one Outcome, and whether the Seed or the pipeline made it (story 8). */
export function RiskOfBias({ studies, outcomeName }: { studies: StudyRob[]; outcomeName: string }) {
  if (!studies.some((s) => s.overall)) return null;
  const shown = DOMAINS.filter((d) => d.key !== "period_and_carryover" || studies.some((s) => has(s, d.key)));
  return (
    <div className="league-scroll">
      <table className="league rob">
        <caption>{outcomeName}: risk of bias (RoB 2) of each study</caption>
        <thead>
          <tr>
            <td />
            {shown.map((d) => (
              <th key={d.key} scope="col">
                <abbr title={d.name}>{d.short}</abbr>
              </th>
            ))}
            <th scope="col">Overall</th>
            <th scope="col">Judged by</th>
          </tr>
        </thead>
        <tbody>
          {studies.map((s) => (
            <tr key={s.study.id}>
              <th scope="row">{s.study.label}</th>
              {s.overall ? (
                <>
                  {shown.map((d) => level(d.key, s.domains.find((x) => x.domain === d.key)))}
                  <td className={`rob-${s.overall}`}>
                    {robLabel[s.overall]}
                    {s.overallDerived && <span title="Worked out from the domains by the Seed's own rule">*</span>}
                  </td>
                  <td>{s.assessedBy === "seed" ? "Seed" : `Pipeline ${s.pipelineVersion ?? ""}`}</td>
                </>
              ) : (
                <>
                  <td colSpan={shown.length + 1} className="rob-none">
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
  );
}

const has = (s: StudyRob, key: Domain) => s.domains.some((d) => d.domain === key);

function level(key: string, judged: StudyRob["domains"][number] | undefined) {
  if (!judged) return <td key={key}>–</td>;
  return (
    <td key={key} className={`rob-${judged.level}`} title={judged.support ?? undefined}>
      {robLabel[judged.level]}
    </td>
  );
}
