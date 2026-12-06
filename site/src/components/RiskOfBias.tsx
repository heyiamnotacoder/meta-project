import type { Rob1Level, RobLevel, StudyRob, StudyRob1, StudyRob2 } from "../generated/snapshot";

type Judged = StudyRob2 | StudyRob1;
type Tool = Judged["tool"];
type Domain = Judged["domains"][number]["domain"];
type Row = StudyRob["domains"][number];

const TOOLS: Record<Tool, { name: string; derivedBy: string; domains: { key: Domain; short: string; name: string }[] }> = {
  rob2: {
    name: "RoB 2",
    derivedBy: "Worked out from the domains by the Seed's own rule",
    domains: [
      { key: "randomisation", short: "D1", name: "Randomisation process" },
      { key: "period_and_carryover", short: "DS", name: "Period and carryover effects (crossover trials)" },
      { key: "deviations_from_intended_interventions", short: "D2", name: "Deviations from the intended interventions" },
      { key: "missing_outcome_data", short: "D3", name: "Missing outcome data" },
      { key: "measurement_of_the_outcome", short: "D4", name: "Measurement of the outcome" },
      { key: "selection_of_the_reported_result", short: "D5", name: "Selection of the reported result" },
    ],
  },
  rob1: {
    name: "RoB 1",
    derivedBy:
      "Worked out from the domains by the Cochrane rule: high if any domain is high, low only if all are low, otherwise unclear. Certainty counts unclear as some concerns.",
    domains: [
      { key: "random_sequence_generation", short: "D1", name: "Random sequence generation" },
      { key: "allocation_concealment", short: "D2", name: "Allocation concealment" },
      { key: "blinding_of_participants_and_personnel", short: "D3", name: "Blinding of participants and personnel" },
      { key: "blinding_of_outcome_assessment", short: "D4", name: "Blinding of outcome assessment" },
      { key: "incomplete_outcome_data", short: "D5", name: "Incomplete outcome data" },
      { key: "selective_reporting", short: "D6", name: "Selective reporting" },
      { key: "other_bias", short: "D7", name: "Other bias" },
    ],
  },
};

export const robLabel: Record<RobLevel | Rob1Level, string> = {
  low: "Low",
  "some-concerns": "Some concerns",
  unclear: "Unclear",
  high: "High",
};

/** Each study's risk of bias for one Outcome, and whether the Seed or the pipeline judged it
 * (story 8): RoB 2, and a Seed's RoB 1 (judged once per study) in a table of its own. Studies
 * not yet assessed are listed in the first table. */
export function RiskOfBias({ studies, outcomeName }: { studies: StudyRob[]; outcomeName: string }) {
  const tools = (Object.keys(TOOLS) as Tool[]).filter((tool) => studies.some((s) => s.tool === tool));
  const notAssessed = studies.filter((s) => s.tool === null);
  return (
    <>
      {tools.map((tool, i) => (
        <RobTable
          key={tool}
          tool={tool}
          studies={[...studies.filter((s) => s.tool === tool), ...(i === 0 ? notAssessed : [])]}
          outcomeName={outcomeName}
        />
      ))}
    </>
  );
}

function RobTable({ tool, studies, outcomeName }: { tool: Tool; studies: StudyRob[]; outcomeName: string }) {
  const { name, derivedBy, domains } = TOOLS[tool];
  const shown = domains.filter((d) => d.key !== "period_and_carryover" || studies.some((s) => has(s, d.key)));
  return (
    <div className="league-scroll">
      <table className="league rob">
        <caption>
          {outcomeName}: risk of bias ({name}) of each study
        </caption>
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
                  {shown.map((d) => level(d.key, s.domains.find((x: Row) => x.domain === d.key)))}
                  <td className={`rob-${s.overall}`}>
                    {robLabel[s.overall]}
                    {s.overallDerived && <span title={derivedBy}>*</span>}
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

const has = (s: StudyRob, key: Domain) => s.domains.some((d: Row) => d.domain === key);

function level(key: string, judged: Row | undefined) {
  if (!judged) return <td key={key}>–</td>;
  return (
    <td key={key} className={`rob-${judged.level}`} title={judged.support ?? undefined}>
      {robLabel[judged.level]}
    </td>
  );
}
