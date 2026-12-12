/* Generated from schema/benchmark.schema.json by scripts/generate-types.mjs. Do not edit. */

/**
 * One arm, or one contrast of contrast-level data (ADR-0017), as compared in extraction agreement.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "DataRow".
 */
export type DataRow =
  | {
      treatment: string;
      events: number;
      total: number;
    }
  | {
      treatment: string;
      mean: number;
      sd: number;
      total: number;
    }
  | {
      treatment: string;
      /**
       * The baseline arm the estimate is against.
       */
      versus: string;
      estimate: number;
      standardError: number;
      /**
       * The baseline arm's own standard error (the contrasts' covariance), where given.
       */
      versusStandardError: number | null;
    };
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
 * Benchmark results for each Pipeline Version, produced by `benchmark` (ADR-0008, ADR-0010). The site's Benchmark page reads nothing else.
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
  /**
   * The search queries the back-test ran, by source: the Living Meta-analysis's own Search Strategy, or the back-test set's before it has one.
   */
  searchQueries: {
    [k: string]: string;
  };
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
  extraction: ExtractionAgreement;
  rob: RobAgreement;
}
/**
 * Every model ID and prompt set that makes an automated decision: screening (triage, eligibility) and extraction (arm-level data and RoB 2).
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "PipelineVersion".
 */
export interface PipelineVersion {
  label: string;
  screeningPromptSet: string;
  triageModel: string;
  eligibilityModel: string;
  extractionPromptSet: string;
  extractionModel: string;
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
 * The pipeline's data for each reference study it extracted (a Seed's, in a back-test), against the reference's own data. An Outcome agrees when the pipeline gives data of the same kind on the same Treatments with the same numbers: counts and totals exactly, means, SDs, estimates and standard errors within the reference's rounding. `outcomes` counts the reference's Outcomes with data for the studies extracted; `arms` counts the reference's arms in them (contrasts, for contrast-level data).
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "ExtractionAgreement".
 */
export interface ExtractionAgreement {
  /**
   * Reference studies the pipeline extracted.
   */
  studies: number;
  outcomes: Rate;
  arms: Rate;
  notExtracted: {
    study: string;
    /**
     * The record extracted from; null when the study had none.
     */
    record: string | null;
    reason: string;
  }[];
  disagreements: ExtractionDisagreement[];
}
/**
 * One Outcome of one study where the pipeline's data differs from the reference's.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "ExtractionDisagreement".
 */
export interface ExtractionDisagreement {
  study: string;
  record: string;
  outcome: string;
  verdict: "different_numbers" | "different_arms" | "different_kind" | "not_extracted" | "not_in_reference";
  /**
   * The reference's data; empty when it has none.
   */
  reference: DataRow[];
  /**
   * The pipeline's data; empty when it extracted none.
   */
  pipeline: DataRow[];
  /**
   * The pipeline's note on the Outcome, where it gave one.
   */
  note: string | null;
  /**
   * Why the reference has no data for it, where it said.
   */
  referenceNote: string | null;
}
/**
 * RoB 2 agreement on each extracted Outcome that both the Seed and the pipeline judged, overall and per domain.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "RobAgreement".
 */
export interface RobAgreement {
  overall: Agreement;
  domains: {
    domain: string;
    agreed: number;
    total: number;
    kappa: number | null;
  }[];
  disagreements: {
    study: string;
    outcome: string;
    domain: string;
    reference: "low" | "some-concerns" | "high";
    pipeline: "low" | "some-concerns" | "high";
    /**
     * The pipeline's reason for its judgement.
     */
    support: string | null;
  }[];
}
/**
 * `agreed` of `total` judgements, with Cohen's kappa (null when it is undefined).
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "Agreement".
 */
export interface Agreement {
  agreed: number;
  total: number;
  kappa: number | null;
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
  status: "covered" | "awaiting";
  dummyStudies: string[];
  /**
   * The ticket that builds this rule's stage, while it has no Dummy Study.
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
/**
 * One extraction Tuning Run (#99, ADR-0025): an extraction Prompt Set run on fixed studies and scored against each reference: the reference extraction (#98) and the Seeds' own data. Kept in benchmark/results/tuning/, never on the site before PROSPERO registration (ADR-0021).
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "ExtractionTuningRun".
 */
export interface ExtractionTuningRun {
  livingMetaAnalysis: {
    id: string;
    title: string;
  };
  promptSet: {
    id: string;
    model: string;
    /**
     * Whether the Prompt Set was a released one, exactly as locked (ADR-0023).
     */
    locked: boolean;
  };
  /**
   * The Living Meta-analysis's extraction rule when the run was made, which Prompt Sets from extraction-11 send to the model (ADR-0032); null when it had none. Absent from reports written before ADR-0032.
   */
  extractionRule?: string | null;
  /**
   * Which studies: the tuning ones (reference extraction and Seed studies) or the held-out ones (scored once, with a locked Prompt Set).
   */
  studies: "tuning" | "held-out";
  ranOn: string;
  /**
   * The git commit the run used, when known.
   */
  codeVersion: string | null;
  references: {
    kind: "reference_extraction" | "seed";
    /**
     * The reference: the reference extraction's folder, or a Seed's citation.
     */
    source: string;
    extraction: ExtractionAgreement;
    rob: RobAgreement;
  }[];
}
/**
 * One screening Tuning Run (#94, ADR-0027): a screening Prompt Set run on chosen Batches of a Living Meta-analysis's Record Snapshot and scored against its Reference Set. Kept in benchmark/results/tuning/, off the site until registration (ADR-0021), so `BenchmarkResults` never holds one.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "ScreeningTuningRun".
 */
export interface ScreeningTuningRun {
  livingMetaAnalysis: string;
  promptSet: ScreeningPromptSet;
  /**
   * The eligibility rule the models were given. Scores under different rules don't compare (ADR-0029).
   */
  eligibilityRule: string;
  /**
   * The Batches screened, by number.
   *
   * @minItems 1
   */
  batches: [number, ...number[]];
  /**
   * Whether this is the run of every Held-out Batch. A Living Meta-analysis has one, with a locked Prompt Set; its score is the one reported in the paper and PROSPERO.
   */
  heldOut: boolean;
  ranOn: string;
  /**
   * The commit the run used, when known.
   */
  codeVersion: string | null;
  snapshot: {
    searchedFrom: string;
    through: string;
    takenOn: string;
  };
  /**
   * Who signed off the Reference Set and when; null before sign-off.
   */
  referenceSignedOff: {
    by: string;
    date: string;
  } | null;
  recordsScreened: number;
  /**
   * Records with an uncertain eligibility decision, held for a human. They count as kept.
   */
  recordsHeldForHuman: number;
  /**
   * Sensitivity is per study the Reference Set includes: kept if any of its records is kept (included or uncertain). Specificity is per record that belongs to no included study: agreed if excluded.
   */
  screening: {
    sensitivity: StageRates;
    specificity: StageRates;
  };
  /**
   * Record-level figures for each kind of record screened. Registry Results are reported apart: a snapshot keeps some the daily run would drop (ADR-0024).
   */
  byRecordKind: RecordKindScore[];
  /**
   * Records whose abstract no longer matched the snapshot's hash, so they were screened on today's.
   */
  abstractsChanged: string[];
  /**
   * Records their source no longer had, so they were screened on the title alone.
   */
  abstractsUnavailable: string[];
  disagreements: ScreeningDisagreement[];
}
/**
 * The screening Prompt Set a Tuning Run scored: its id, fingerprint (ADR-0023), whether it is locked, and the models it calls.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "ScreeningPromptSet".
 */
export interface ScreeningPromptSet {
  id: string;
  fingerprint: string;
  locked: boolean;
  label: string;
  triageModel: string;
  eligibilityModel: string;
}
/**
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "RecordKindScore".
 */
export interface RecordKindScore {
  kind: "journal_article" | "preprint" | "registry_result";
  recordsScreened: number;
  recordsHeldForHuman: number;
  specificity: StageRates;
}
/**
 * A study the Reference Set includes that the automation lost, or a record it kept that the Reference Set did not include.
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "ScreeningDisagreement".
 */
export interface ScreeningDisagreement {
  kind: "missed_included_study" | "kept_record_not_included";
  /**
   * The study's label, or null for a record that reports no trial.
   */
  study: string | null;
  stage: "search" | "triage" | "eligibility";
  referenceDecision: "include" | "exclude" | null;
  /**
   * The Reference Set's reason for excluding the record.
   */
  referenceReason: string | null;
  records: RecordVerdict[];
}
/**
 * The Seed-study check of a screening Prompt Set (#96): the PubMed reports of every study a back-test set's Seed included, screened with the Prompt Set and scored against the Seed. Prompt tuning's regression check: a candidate must lose no study the live set kept. Kept in benchmark/results/tuning/, off the site until registration (ADR-0021).
 *
 * This interface was referenced by `BenchmarkResults`'s JSON-Schema
 * via the `definition` "SeedStudyCheck".
 */
export interface SeedStudyCheck {
  livingMetaAnalysis: string;
  /**
   * The Seed Meta-analysis whose included studies are checked, as cited.
   */
  seed: string;
  promptSet: ScreeningPromptSet;
  /**
   * The eligibility rule the models were given. Scores under different rules don't compare (ADR-0029).
   */
  eligibilityRule: string;
  ranOn: string;
  /**
   * The commit the check used, when known.
   */
  codeVersion: string | null;
  recordsScreened: number;
  sensitivity: StageRates1;
  /**
   * Included studies with no report PubMed returned, so not checked here.
   */
  notChecked: string[];
  /**
   * Included studies none of whose reports was kept.
   */
  lost: ScreeningDisagreement[];
}
/**
 * Agreement at each stage. `triage` is of the cases the search found, `eligibility` of the cases that passed triage, and `overall` of every case (for sensitivity, studies the search never found count as missed).
 */
export interface StageRates1 {
  triage: Rate;
  eligibility: Rate;
  overall: Rate;
}
