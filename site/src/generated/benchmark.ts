/* Generated from schema/benchmark.schema.json by scripts/generate-types.mjs. Do not edit. */

/**
 * Benchmark results for each Pipeline Version, produced by `benchmark` (ADR-0006). The site's Benchmark section reads nothing else.
 */
export interface BenchmarkResults {
  schemaVersion: 1;
  backTests: BackTest[];
}
/**
 * One back-test: the pipeline run blind from `asOf` to `through` (the Seed's last search), scored against the Seed's own included and excluded studies.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "BackTest".
 */
export interface BackTest {
  livingMetaAnalysis: {
    id: string;
    title: string;
  };
  /**
   * The Seed Meta-analysis whose verdicts are the reference standard.
   */
  seed: string;
  asOf: string;
  through: string;
  ranOn: string;
  pipelineVersion: PipelineVersion;
  recordsScreened: number;
  /**
   * Records with an uncertain eligibility decision, held for a human. They count as kept.
   */
  recordsHeldForHuman: number;
  /**
   * Sensitivity is per Seed-included study: kept if any of its records is kept (included or uncertain). Specificity is per record that belongs to no Seed-included study: agreed if excluded.
   */
  screening: {
    sensitivity: StageRates;
    specificity: StageRates;
  };
  disagreements: Disagreement[];
}
/**
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "PipelineVersion".
 */
export interface PipelineVersion {
  label: string;
  promptSet: string;
  triageModel: string;
  eligibilityModel: string;
}
/**
 * Agreement at each stage. `triage` is of the cases the search found, `eligibility` of the cases that passed triage, and `overall` of every case (for sensitivity, studies the search never found count as missed).
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "StageRates".
 */
export interface StageRates {
  triage: Rate;
  eligibility: Rate;
  overall: Rate;
}
/**
 * `agreed` of `total` cases on which the automation agreed with the Seed. The rate is undefined when `total` is 0.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "Rate".
 */
export interface Rate {
  agreed: number;
  total: number;
}
/**
 * A Seed-included study the automation lost, or a record it kept that the Seed did not include.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "Disagreement".
 */
export interface Disagreement {
  kind: "missed_included_study" | "kept_record_seed_did_not_include";
  /**
   * The Seed study's label, or null for a record the Seed did not name.
   */
  study: string | null;
  stage: "search" | "triage" | "eligibility";
  /**
   * null for a record the Seed never named; it counts as one the Seed did not include.
   */
  seedDecision: "include" | "exclude" | null;
  /**
   * The Seed's reason for an exclusion, when it gave one.
   */
  seedReason: string | null;
  records: RecordVerdict[];
}
/**
 * The automation's decision on one record, with its reason.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "RecordVerdict".
 */
export interface RecordVerdict {
  id: string;
  title: string;
  decision: "excluded_at_triage" | "excluded_at_eligibility" | "uncertain" | "included";
  reason: string;
}
