import type { ComparisonCertainty, DomainRating } from "../generated/snapshot";

const DOMAINS: { key: keyof ComparisonCertainty["domains"]; name: string }[] = [
  { key: "withinStudyBias", name: "Within-study bias" },
  { key: "reportingBias", name: "Reporting bias" },
  { key: "imprecision", name: "Imprecision" },
  { key: "heterogeneity", name: "Heterogeneity" },
  { key: "incoherence", name: "Incoherence" },
];

const concernLabel: Record<DomainRating["concern"], string> = {
  "no-concerns": "No concerns",
  "some-concerns": "Some concerns",
  "major-concerns": "Major concerns",
  "not-assessed": "Not assessed",
};

const levelLabel: Record<NonNullable<ComparisonCertainty["level"]>, string> = {
  high: "High",
  moderate: "Moderate",
  low: "Low",
  "very-low": "Very low",
};

interface Props {
  certainty: ComparisonCertainty[];
  name: (id: string) => string;
  outcomeName: string;
}

/** How far to trust each comparison: fixed CINeMA rules, one judgement per domain (story 7). */
export function CertaintyTable({ certainty, name, outcomeName }: Props) {
  if (certainty.length === 0) return null;
  return (
    <div className="league-scroll">
      <table className="league certainty">
        <caption>
          {outcomeName}: certainty of evidence for each comparison (CINeMA domains; hover a judgement for the reason)
        </caption>
        <thead>
          <tr>
            <td />
            <th scope="col">Certainty</th>
            {DOMAINS.map((d) => (
              <th key={d.key} scope="col">
                {d.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {certainty.map((c) => (
            <tr key={`${c.treatment}|${c.versus}`}>
              <th scope="row">
                {name(c.treatment)} vs {name(c.versus)}
              </th>
              <td className={c.level ? `certainty-${c.level}` : undefined}>
                {c.level ? levelLabel[c.level] : "Not rated yet"}
              </td>
              {DOMAINS.map(({ key }) => {
                const rating = c.domains[key];
                return (
                  <td key={key} className={`concern-${rating.concern}`}>
                    <span title={rating.reason}>{concernLabel[rating.concern]}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
