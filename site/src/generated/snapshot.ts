/* Generated from schema/snapshot.schema.json by scripts/generate-types.mjs. Do not edit. */

/**
 * One study's risk of bias judgement for this Outcome: RoB 2 for the Outcome, or, for a Seed that used the original Cochrane tool, the Seed's RoB 1 for the whole study. A Seed study keeps the Seed's own judgement; a study the pipeline included was judged by the Pipeline Version named.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "StudyRob".
 */
export type StudyRob = StudyRob2 | StudyRob1 | StudyRobNotAssessed;
/**
 * RoB 2's levels: low, some concerns, high.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "RobLevel".
 */
export type RobLevel = "low" | "some-concerns" | "high";
/**
 * Why the domain was judged so, where the judge gave a reason (the pipeline always does).
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "RobSupport".
 */
export type RobSupport = string | null;
/**
 * RoB 1's levels: low, unclear, high.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Rob1Level".
 */
export type Rob1Level = "low" | "unclear" | "high";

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
  /**
   * Every Included Study, ordered by id.
   */
  studies: IncludedStudy[];
  screening?: Screening;
  /**
   * Update Notes, newest first: one for each published version up to this one.
   */
  updates: UpdateNote[];
  version?: Version;
  seed?: Seed;
  /**
   * The PROSPERO registration number, once registered (spec story 73).
   */
  prospero?: string;
  /**
   * Present while the daily runs go on before PROSPERO registration, to test the automation first (ADR-0021). The page says the analysis is unregistered.
   */
  proofOfConcept?: {
    /**
     * When the Maintainer started the proof of concept.
     */
    since: string;
  };
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Outcome".
 */
export interface Outcome {
  id: string;
  name: string;
  /**
   * OR: odds ratio, shown as a ratio (no effect at 1). MD: mean difference and SMD: standardised mean difference, shown as differences (no effect at 0).
   */
  effectMeasure: "OR" | "MD" | "SMD";
  /**
   * Kind of 95% interval: confidence (frequentist) or credible (Bayesian).
   */
  interval: "confidence" | "credible";
  /**
   * Null while no study connects to the reference, so nothing is estimated yet.
   */
  model: Model | null;
  /**
   * Studies pooled in the estimates. Studies that report the Outcome but cannot be pooled are not counted; they are in notPooled.
   */
  studyCount: number;
  reference: Treatment;
  /**
   * Each Treatment vs the reference, on the effect measure's own scale. Empty while model is null.
   */
  estimates: Estimate[];
  network: Network;
  /**
   * The league table: every ordered pair of pooled Treatments, on the effect measure's own scale.
   */
  league: Comparison[];
  /**
   * Null while no study connects to the reference, so nothing is estimated yet.
   */
  ranking: Ranking | null;
  /**
   * Included Studies that report this Outcome but add nothing to its estimates, with the reason.
   */
  notPooled: NotPooledStudy[];
  /**
   * Each comparison of the pooled network once (the later Treatment vs the earlier, reference first), rated by fixed CINeMA rules (ADR-0012). Empty while nothing is estimated. Optional so that versions frozen before certainty was shown stay valid (ADR-0011); the pipeline always writes it.
   */
  certainty?: ComparisonCertainty[];
  /**
   * RoB 2 of each study with data for this Outcome. Optional so that versions frozen before RoB was shown stay valid (ADR-0011); the pipeline always writes it.
   */
  riskOfBias?: StudyRob[];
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
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "NotPooledStudy".
 */
export interface NotPooledStudy {
  study: Study;
  reason:
    | "not-connected"
    | "data-not-extractable"
    | "unusable-design"
    | "fewer-than-two-arms"
    | "no-events-in-any-arm"
    | "no-events-in-two-arms"
    | "held-for-maintainer"
    | "excluded-by-maintainer"
    | "other-age-group";
  reasonLabel: string;
  /**
   * One sentence on this study's case, when there is more to say than the reason.
   */
  detail: string | null;
}
/**
 * An Included Study.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Study".
 */
export interface Study {
  id: string;
  label: string;
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "ComparisonCertainty".
 */
export interface ComparisonCertainty {
  treatment: string;
  versus: string;
  /**
   * Null when a study the estimate rests on has no RoB judgement yet.
   */
  level: "high" | "moderate" | "low" | "very-low" | null;
  domains: {
    withinStudyBias: DomainRating;
    reportingBias: DomainRating;
    imprecision: DomainRating;
    heterogeneity: DomainRating;
    incoherence: DomainRating;
  };
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "DomainRating".
 */
export interface DomainRating {
  concern: "no-concerns" | "some-concerns" | "major-concerns" | "not-assessed";
  reason: string;
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "StudyRob2".
 */
export interface StudyRob2 {
  study: Study;
  tool: "rob2";
  overall: RobLevel;
  /**
   * True when the source gave only the domains and the overall judgement was worked out from them by the source's own rule.
   */
  overallDerived: boolean;
  /**
   * In the tool's order. Period and carryover appears for crossover trials only.
   */
  domains: {
    domain:
      | "randomisation"
      | "period_and_carryover"
      | "deviations_from_intended_interventions"
      | "missing_outcome_data"
      | "measurement_of_the_outcome"
      | "selection_of_the_reported_result";
    level: RobLevel;
    support?: RobSupport;
  }[];
  assessedBy: "seed" | "pipeline";
  pipelineVersion: string | null;
}
/**
 * A Seed's RoB 1 for the whole study. The overall is always worked out from the domains, by the Cochrane rule: high if any domain is high, low if all are low, otherwise unclear.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "StudyRob1".
 */
export interface StudyRob1 {
  study: Study;
  tool: "rob1";
  overall: Rob1Level;
  overallDerived: true;
  /**
   * In the tool's order.
   */
  domains: {
    domain:
      | "random_sequence_generation"
      | "allocation_concealment"
      | "blinding_of_participants_and_personnel"
      | "blinding_of_outcome_assessment"
      | "incomplete_outcome_data"
      | "selective_reporting"
      | "other_bias";
    level: Rob1Level;
    support?: RobSupport;
  }[];
  assessedBy: "seed";
  pipelineVersion: null;
}
/**
 * A study not yet assessed for this Outcome.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "StudyRobNotAssessed".
 */
export interface StudyRobNotAssessed {
  study: Study;
  tool: null;
  overall: null;
  overallDerived: false;
  /**
   * @maxItems 0
   */
  domains: [];
  assessedBy: "seed" | "pipeline";
  pipelineVersion: string | null;
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "IncludedStudy".
 */
export interface IncludedStudy {
  id: string;
  label: string;
  /**
   * Where the study's data comes from. A registry_result (results posted on a trial registry, not yet through journal peer review) is labelled on the site and is replaced by its journal publication once that appears.
   */
  report: "journal_publication" | "registry_result";
  registryIds: string[];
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
   * Preprints, rejected by rule before triage: preprints are never evidence.
   */
  excludedAsPreprints: number;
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
/**
 * What one update changed. The facts are written by code from the difference between versions; the prose may state only those facts.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "UpdateNote".
 */
export interface UpdateNote {
  version: string;
  date: string;
  facts: string[];
  prose: string;
  /**
   * The model that wrote the prose, or "code" when the model's prose was not used.
   */
  proseBy: string;
  pipelineVersion: string;
  /**
   * Present (true) when the update is a Conclusion Flip: it moved a Treatment-vs-placebo interval across no effect, reversed an effect's direction or changed the top-ranked Treatment, so it is marked as pending a human check.
   */
  pendingHumanCheck?: true;
}
/**
 * Present only in a frozen, dated version (ADR-0011), never in the current snapshot.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Version".
 */
export interface Version {
  /**
   * The version's id and the last part of its URL: its date, with -2, -3... for a later update the same day.
   */
  id: string;
  date: string;
}
/**
 * The Seed Meta-analysis this Living Meta-analysis started from, what its licence lets the site show, and how well its published pooled estimates are reproduced (#9). Absent without a Seed. Never the Seed's trial-level data.
 *
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "Seed".
 */
export interface Seed {
  citation: string;
  doi: string;
  pmid?: string;
  lastSearch: string;
  /**
   * What the Seed's licence lets the site show, for the reader.
   */
  licence: string;
  /**
   * How a reproduced estimate is judged to match.
   */
  tolerance: string;
  reproduction: OutcomeReproduction[];
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "OutcomeReproduction".
 */
export interface OutcomeReproduction {
  outcomeId: string;
  /**
   * Published results reproduced: estimates with both 95% interval bounds, and rankings where the Seed printed them.
   */
  matched: number;
  total: number;
  /**
   * Why the others differ, with the evidence.
   */
  trace?: string;
  /**
   * Present when the Seed published no results for the Outcome: what it says instead. Nothing is then compared (total is 0).
   */
  notPublished?: string;
}
/**
 * This interface was referenced by `SiteSnapshot`'s JSON-Schema
 * via the `definition` "PositiveBounds".
 */
export interface PositiveBounds {
  estimate?: {
    [k: string]: unknown;
  };
  lower?: {
    [k: string]: unknown;
  };
  upper?: {
    [k: string]: unknown;
  };
}
