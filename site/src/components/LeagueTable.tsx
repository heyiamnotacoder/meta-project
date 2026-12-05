import type { Comparison, Outcome } from "../generated/snapshot";
import { effectMeasures, type EffectMeasure } from "./effectMeasures";
import { intervalLabel } from "./labels";

interface Props {
  league: Comparison[];
  /** Row and column order, e.g. best ranked first. */
  order: string[];
  name: (id: string) => string;
  effectMeasure: EffectMeasure;
  interval: Outcome["interval"];
}

/** Every pair of Treatments: the cell in row A, column B is A vs B. */
export function LeagueTable({ league, order, name, effectMeasure, interval }: Props) {
  const cell = new Map(league.map((c) => [`${c.treatment}|${c.versus}`, c]));
  const { noEffect } = effectMeasures[effectMeasure];
  const excludesNoEffect = (c: Comparison) => c.lower > noEffect || c.upper < noEffect;

  return (
    <div className="league-scroll">
      <table className="league">
        <caption>
          League table: {effectMeasure} of the row Treatment vs the column Treatment ({intervalLabel[interval]})
        </caption>
        <thead>
          <tr>
            <td />
            {order.map((id) => (
              <th key={id} scope="col">
                {name(id)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {order.map((row) => (
            <tr key={row}>
              <th scope="row">{name(row)}</th>
              {order.map((column) => {
                if (row === column) return <td key={column} className="league-diagonal" />;
                const c = cell.get(`${row}|${column}`);
                return (
                  <td key={column} className={c && excludesNoEffect(c) ? "league-clear" : undefined}>
                    {c ? `${format(c.estimate)} (${format(c.lower)} to ${format(c.upper)})` : "–"}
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

const format = (value: number) => value.toFixed(2);
