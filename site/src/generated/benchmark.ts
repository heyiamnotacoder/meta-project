/* Generated from schema/benchmark.schema.json by scripts/generate-types.mjs. Do not edit. */

/**
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "DecisionRule".
 */
export type DecisionRule =
  | "uncertain-eligibility"
  | "outcome-definition-mismatch"
  | "shared-registry-id"
  | "retraction"
  | "multi-arm"
  | "crossover"
  | "cluster-rct"
  | "partial-reporting"
  | "data-not-extractable"
  | "new-treatment"
  | "not-connected"
  | "registry-result"
  | "preprint"
  | "conclusion-flip"
  | "new-inconsistency";

/**
 * Benchmark results for each Pipeline Version, produced by `benchmark` (ADR-0008, ADR-0009). The site's Benchmark page reads nothing else.
 */
export interface BenchmarkResults {
  schemaVersion: 1;
  backTests: BackTest[];
  benchmarkRuns: BenchmarkRun[];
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
/**
 * One hand run (ticket #21): every Dummy Study through the daily pipeline with the Pipeline Version's models, and every NMA engine against its reference fixtures.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "BenchmarkRun".
 */
export interface BenchmarkRun {
  ranOn: string;
  pipelineVersion: PipelineVersion;
  /**
   * The git commit the run used, when known.
   */
  codeVersion: string | null;
  dummyStudies: DummyStudyResult[];
  ruleCoverage: RuleCoverage[];
  statistics: StatisticsSuite[];
}
/**
 * One Dummy Study, scored against its known correct outcome.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "DummyStudyResult".
 */
export interface DummyStudyResult {
  id: string;
  rule: DecisionRule;
  /**
   * What makes this made-up study test its rule.
   */
  summary: string;
  /**
   * The known correct outcome.
   */
  expected: string;
  /**
   * What the pipeline did, in the same terms.
   */
  observed: string;
  /**
   * Why, as the pipeline recorded it (such as the model's reason).
   */
  detail: string;
  passed: boolean;
}
/**
 * One decision rule from the spec and the Dummy Studies that test it.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "RuleCoverage".
 */
export interface RuleCoverage {
  rule: DecisionRule;
  group: "Escalation trigger" | "Design rule" | "Network growth" | "Evidence source" | "Update check";
  description: string;
  /**
   * covered: every stage of the rule is tested; partial: a Dummy Study tests the stage built so far, and `awaiting` names the ticket that builds the rest; awaiting: no stage is testable yet.
   */
  status: "covered" | "partial" | "awaiting";
  dummyStudies: string[];
  /**
   * The ticket the rule still waits for; null once fully covered.
   */
  awaiting: string | null;
}
/**
 * One reference program (such as R netmeta) and the engine that must match it.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "StatisticsSuite".
 */
export interface StatisticsSuite {
  reference: string;
  referenceVersion: string | null;
  engine: string;
  status: "ran" | "pending";
  /**
   * For a pending suite, the ticket that builds the engine.
   */
  awaiting: string | null;
  passed: boolean;
  cases: StatisticsCase[];
}
/**
 * One fixture fitted with one model.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "StatisticsCase".
 */
export interface StatisticsCase {
  name: string;
  passed: boolean;
  checks: StatisticsCheck[];
}
/**
 * One quantity compared with the reference.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "StatisticsCheck".
 */
export interface StatisticsCheck {
  quantity: string;
  compared: number;
  /**
   * Largest difference from the reference; null when the two do not report the same values.
   */
  maxDifference: number | null;
  tolerance: number;
  passed: boolean;
}
