/* Generated from schema/snapshot.schema.json by scripts/generate-types.mjs. Do not edit. */

/**
 * Everything the site shows, produced by `reporting`. The site reads nothing else.
 */
export interface SiteSnapshot {
  schemaVersion: 1;
  livingMetaAnalyses: LivingMetaAnalysis[];
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "LivingMetaAnalysis".
 */
export interface LivingMetaAnalysis {
  id: string;
  title: string;
  condition: string;
  framework: "frequentist" | "bayesian";
  outcomes: Outcome[];
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Outcome".
 */
export interface Outcome {
  id: string;
  name: string;
  effectMeasure: "OR";
  /**
   * Kind of 95% interval: confidence (frequentist) or credible (Bayesian).
   */
  interval: "confidence" | "credible";
  model: Model;
  /**
   * Studies pooled in the estimates. Studies that report the Outcome but cannot be pooled are not counted.
   */
  studyCount: number;
  reference: Treatment;
  /**
   * Each Treatment vs the reference, on the ratio scale.
   */
  estimates: Estimate[];
  network: Network;
  /**
   * The league table: every ordered pair of pooled Treatments, on the ratio scale.
   */
  league: Comparison[];
  ranking: Ranking;
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Model".
 */
export interface Model {
  effects: "common" | "random";
  tau2: number;
  /**
   * I² from 0 to 1 (frequentist); null when there are no degrees of freedom or the engine does not report it.
   */
  i2: number | null;
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Treatment".
 */
export interface Treatment {
  id: string;
  name: string;
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Estimate".
 */
export interface Estimate {
  treatment: Treatment;
  estimate: number;
  lower: number;
  upper: number;
}
/**
 * What the network diagram draws: every Treatment in the data and every pair compared head-to-head.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Network".
 */
export interface Network {
  treatments: NetworkTreatment[];
  comparisons: DirectComparison[];
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "NetworkTreatment".
 */
export interface NetworkTreatment {
  treatment: Treatment;
  studyCount: number;
  participants: number;
  /**
   * False when no study of this Treatment could be pooled (e.g. none connects it to the reference), so it has no estimates.
   */
  pooled: boolean;
}
/**
 * Two Treatments compared head-to-head in at least one study.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "DirectComparison".
 */
export interface DirectComparison {
  /**
   * Treatment ids, as in Network.treatments.
   *
   * @minItems 2
   * @maxItems 2
   */
  treatments: [string, string];
  studyCount: number;
}
/**
 * Treatment vs versus (Treatment ids, as in Network.treatments).
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Comparison".
 */
export interface Comparison {
  treatment: string;
  versus: string;
  estimate: number;
  lower: number;
  upper: number;
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Ranking".
 */
export interface Ranking {
  /**
   * P-score (frequentist) or SUCRA (Bayesian).
   */
  method: "P-score" | "SUCRA";
  /**
   * Best first.
   */
  scores: RankScore[];
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "RankScore".
 */
export interface RankScore {
  /**
   * Treatment id, as in Network.treatments.
   */
  treatment: string;
  /**
   * From 0 (certainly worst) to 1 (certainly best).
   */
  score: number;
}
