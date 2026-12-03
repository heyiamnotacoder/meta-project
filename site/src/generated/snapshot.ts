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
  screening?: Screening;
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
/**
 * The daily search so far, counted from the Screening Ledger. Present once the Living Meta-analysis is searched.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Screening".
 */
export interface Screening {
  /**
   * The last day the Screening Ledger changed (YYYY-MM-DD), or null before the first screened record.
   */
  lastUpdated: string | null;
  prisma: Prisma;
}
/**
 * PRISMA flow of the records found by the daily search since the Seed's last search.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Prisma".
 */
export interface Prisma {
  /**
   * Records screened. A record found again by a later search is not counted twice.
   */
  recordsScreened: number;
  /**
   * Excluded on title and abstract by the high-recall triage.
   */
  excludedAtTriage: number;
  assessedForEligibility: number;
  excludedAtEligibility: number;
  exclusionReasons: ExclusionReason[];
  /**
   * Held for the Maintainer by an open Escalation (uncertain eligibility, or a registry ID shared with an Included Study).
   */
  awaitingHumanDecision: number;
  eligible: number;
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "ExclusionReason".
 */
export interface ExclusionReason {
  category:
    | "not_randomised"
    | "wrong_population"
    | "wrong_intervention"
    | "wrong_comparator"
    | "no_eligible_outcome"
    | "not_a_trial_report"
    | "other"
    | "excluded_by_maintainer";
  label: string;
  count: number;
}
