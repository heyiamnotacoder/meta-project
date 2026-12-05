import type { Outcome } from "../generated/snapshot";
import { linearScale } from "./linearScale";
import { logScale } from "./logScale";

export type EffectMeasure = Outcome["effectMeasure"];

export interface Scale {
  x: (value: number) => number;
  ticks: number[];
}

interface MeasureDisplay {
  /** The value that means no difference from the reference. */
  noEffect: number;
  /** An axis over the plotted values: log for ratios, linear for differences. */
  scale: (values: number[], width: number) => Scale;
  /** Axis captions either side of no effect. */
  lower: string;
  higher: string;
}

/** How the site shows each effect measure: ratios on a log axis around 1, differences on
 * a linear axis around 0. */
export const effectMeasures: Record<EffectMeasure, MeasureDisplay> = {
  OR: { noEffect: 1, scale: logScale, lower: "Lower odds than reference", higher: "Higher odds than reference" },
  MD: { noEffect: 0, scale: linearScale, lower: "Lower than reference", higher: "Higher than reference" },
  SMD: { noEffect: 0, scale: linearScale, lower: "Lower than reference", higher: "Higher than reference" },
};
