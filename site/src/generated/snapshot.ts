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
  studyCount: number;
  reference: Treatment;
  /**
   * Each Treatment vs the reference, on the ratio scale.
   */
  estimates: Estimate[];
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Model".
 */
export interface Model {
  effects: "common" | "random";
  tau2: number;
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
