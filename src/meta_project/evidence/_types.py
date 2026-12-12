"""The evidence state of one Living Meta-analysis, as read from the evidence store."""

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from functools import cached_property
from typing import Literal, get_args

Effects = Literal["common", "random"]
FrequentistStyle = Literal["netmeta", "stata-reml"]
"""The Seed's frequentist model: R `netmeta` or Stata `network`/`mvmeta` REML (ADR-0002)."""
Direction = Literal["higher", "lower"]
Purpose = Literal["real", "skeleton", "benchmark"]
PURPOSES: tuple[Purpose, ...] = get_args(Purpose)

Registration = Literal["registered", "proof-of-concept", "unregistered"]
"""Where a Living Meta-analysis stands with PROSPERO (ADR-0016, ADR-0021)."""

DUMMY_SOURCE = "dummy"
"""The search source of every Dummy Study's record. Only a Living Meta-analysis whose
purpose is `benchmark` may hold one (spec #1: a Dummy Study never enters a Living
Meta-analysis)."""
OutcomeKind = Literal["binary", "continuous"]
OUTCOME_KINDS: tuple[OutcomeKind, ...] = get_args(OutcomeKind)
AgeGroup = Literal["adults", "children"]
"""The protocol's split of trials by age, which its Seed analyses as separate networks:
`children` when every participant is under 18 (children, adolescents or both) or most
are; `adults` otherwise, including mixed adult and adolescent trials of mostly adults."""
AGE_GROUPS: tuple[AgeGroup, ...] = get_args(AgeGroup)
EffectMeasure = Literal["OR", "MD", "SMD"]
EFFECT_MEASURES: dict[OutcomeKind, tuple[EffectMeasure, ...]] = {
    "binary": ("OR",),
    "continuous": ("MD", "SMD"),
}
"""The effect measures each kind of Outcome can be analysed with: odds ratios for binary
Outcomes; for continuous ones, the mean difference when every study uses one scale, or
the standardised mean difference when they use different scales (ADR-0014)."""


class EvidenceError(ValueError):
    """An evidence file is missing, malformed or inconsistent with its definition."""


@dataclass(frozen=True)
class TreatmentAddition:
    """When the pipeline created a Treatment for an eligible drug new to the network."""

    version: str
    """The version that added it."""
    study: str
    """The Included Study whose arm it was created for."""


@dataclass(frozen=True)
class Treatment:
    id: str
    name: str
    added: TreatmentAddition | None = None
    """None for a Treatment of the definition (the Seed's); set for one the pipeline
    created automatically, at the Seed's level of detail (spec #1, story 49)."""

    @property
    def name_key(self) -> str:
        """The name with case, spaces and punctuation ignored: "Drug 5mg" is "drug 5 mg"."""
        return treatment_name_key(self.name)


def treatment_name_key(name: str) -> str:
    return re.sub(r"[\W_]+", "", name.casefold())


@dataclass(frozen=True)
class Outcome:
    id: str
    name: str
    kind: OutcomeKind
    """Binary Outcomes have `ArmCount` data, continuous ones `ArmMean` data. Either kind
    can instead have `ContrastData` on its effect measure's analysis scale (ADR-0017)."""
    effect_measure: EffectMeasure
    better: Direction
    """Whether a higher or a lower effect measure is better for patients (for rankings)."""

    def __post_init__(self) -> None:
        if self.effect_measure not in EFFECT_MEASURES[self.kind]:
            raise EvidenceError(
                f"Outcome {self.id!r}: a {self.kind} Outcome's effect measure must be one of "
                f"{EFFECT_MEASURES[self.kind]}, got {self.effect_measure!r}"
            )


@dataclass(frozen=True)
class FrequentistAnalysis:
    """Analysed like a frequentist Seed, `netmeta`-style or Stata-REML-style."""

    effects: Effects
    style: FrequentistStyle = "netmeta"
    """`model.style` in the definition file; `netmeta` unless it says otherwise."""

    @property
    def framework(self) -> Literal["frequentist"]:
        return "frequentist"


@dataclass(frozen=True)
class LogNormalVariance:
    """The between-study variance ~ log-normal(`meanlog`, `sdlog`²): gemtc's
    `mtc.hy.prior("var", "dlnorm", meanlog, 1 / sdlog^2)`."""

    meanlog: float
    sdlog: float


@dataclass(frozen=True)
class BayesianPriors:
    """A Seed's own gemtc priors for one kind of Outcome, as it set them in `mtc.model`
    (`model.priors` in the definition). What it leaves out stays gemtc's default, and its
    node-splits are fitted with gemtc's defaults, as `mtc.nodesplit` without priors."""

    om_scale: float | None = None
    """gemtc's `om.scale`, fixed; None to work it out from the data as gemtc does."""
    heterogeneity: LogNormalVariance | None = None
    """None for gemtc's default, the between-study SD ~ U(0, om.scale)."""


@dataclass(frozen=True)
class BayesianAnalysis:
    """Analysed like a Bayesian Seed (`gemtc`), with a fixed random seed (ADR-0002)."""

    effects: Effects
    random_seed: int
    priors: Mapping[OutcomeKind, BayesianPriors] = field(default_factory=dict)
    """The Seed's own priors by Outcome kind, where it set any."""

    @property
    def framework(self) -> Literal["bayesian"]:
        return "bayesian"


Analysis = FrequentistAnalysis | BayesianAnalysis
"""The statistical framework and model a Living Meta-analysis copies from its Seed."""


@dataclass(frozen=True)
class SearchStrategy:
    """The saved database queries of one Living Meta-analysis, one per searched source."""

    seed_last_search: date
    """The Seed Meta-analysis's last search date, where the first search window starts."""
    queries: Mapping[str, str]
    """Query text keyed by source name, such as `pubmed`."""


Republish = Literal["arm-level", "derived-estimates-only"]
REPUBLISH: tuple[Republish, ...] = get_args(Republish)
"""What the site may show from a Seed's data (docs/seed-dataset-audit.md, spec story 36)."""


@dataclass(frozen=True)
class SignOff:
    """A Maintainer's sign-off: who checked, and when."""

    by: str
    on: date


@dataclass(frozen=True)
class SeedMetaAnalysis:
    """The published meta-analysis a Living Meta-analysis was rebuilt from at launch."""

    citation: str
    doi: str
    pmid: str
    data: str
    """Where the Seed's data was published (a URL)."""
    last_search: date
    republish: Republish
    data_signed_off: SignOff | None = None
    """Set once the Maintainer has checked the Seed data loaded into the evidence store.
    Until then the Living Meta-analysis is not published."""


@dataclass(frozen=True)
class LivingMetaAnalysisDefinition:
    """A Living Meta-analysis's definition: what it covers and how it is analysed."""

    id: str
    title: str
    condition: str
    analysis: Analysis
    reference_treatment: str
    treatments: tuple[Treatment, ...]
    outcomes: tuple[Outcome, ...]
    eligibility_rule: str | None = None
    """What a study must be to be included. Required once there is a Search Strategy."""
    extraction_rule: str | None = None
    """The protocol's rules for the data each Outcome takes: time point, analysis set,
    instruments, and how arms map to Treatments. Sent to the extraction model by the
    Prompt Sets that read it (#100)."""
    search: SearchStrategy | None = None
    """None until the Living Meta-analysis is searched daily."""
    purpose: Purpose = "real"
    """`skeleton` for the made-up Living Meta-analyses that test the plumbing end to end,
    `benchmark` for the made-up ones the Benchmark runs Dummy Studies through. Every other
    Living Meta-analysis is `real`. Only a `benchmark` one takes Dummy Studies, and only a
    `real` one can go Live (`EvidenceState.go_live_blockers`)."""
    prospero: str | None = None
    """The PROSPERO registration number (`CRD` and 11 or 12 digits), once registered."""
    proof_of_concept: SignOff | None = None
    """Set when the Maintainer starts the daily runs before registering on PROSPERO, to see
    the pilot add a trial newer than its Seed first (ADR-0021). It stays as the record of
    when the unregistered runs began once `prospero` is added."""
    seed: SeedMetaAnalysis | None = None
    """None for a Living Meta-analysis without a Seed (the Skeleton)."""
    analysed_age_group: AgeGroup | None = None
    """The one age group its networks analyse, when its protocol analyses each apart. A
    trial of the other stays an Included Study but no Outcome pools it. None analyses
    every trial (#121)."""

    @property
    def registration(self) -> Registration:
        """Registered once there is a PROSPERO number; before that, a Proof of Concept if
        the Maintainer started one. Either lets a Living Meta-analysis go Live."""
        if self.prospero is not None:
            return "registered"
        return "proof-of-concept" if self.proof_of_concept is not None else "unregistered"

    @property
    def framework(self) -> Literal["frequentist", "bayesian"]:
        return self.analysis.framework

    @property
    def effects(self) -> Effects:
        return self.analysis.effects

    def analyses(self, study: "IncludedStudy") -> bool:
        """Whether its networks pool `study`, by age group: a study with no recorded age
        group (such as a Seed's, loaded by the Seed's own rule) is analysed."""
        group = study.age_group
        return self.analysed_age_group is None or group is None or group == self.analysed_age_group

    def treatment(self, treatment_id: str) -> Treatment:
        return next(t for t in self.treatments if t.id == treatment_id)

    def with_treatments(self, treatments: Iterable[Treatment]) -> "LivingMetaAnalysisDefinition":
        """The definition with Treatments the pipeline added for drugs new to the network.
        An id or name already in the network raises `EvidenceError`."""
        current = list(self.treatments)
        for treatment in treatments:
            if treatment.added is None:
                raise EvidenceError(f"Treatment {treatment.id} was not added by an update")
            if any(t.id == treatment.id or t.name_key == treatment.name_key for t in current):
                raise EvidenceError(f"Treatment {treatment.id} ({treatment.name}) already exists")
            current.append(treatment)
        return replace(self, treatments=tuple(current))


@dataclass(frozen=True)
class ArmCount:
    """Binary arm-level data: `events` of `total` participants on one Treatment."""

    treatment: str
    events: int
    total: int


@dataclass(frozen=True)
class ArmMean:
    """Continuous arm-level data: the mean and standard deviation of `total` participants'
    scores on one Treatment (at follow-up, or change from baseline, as the Outcome says)."""

    treatment: str
    mean: float
    sd: float
    total: int


ArmData = tuple[ArmCount, ...] | tuple[ArmMean, ...]
"""One study's arm-level data for one Outcome: counts for a binary Outcome, means for a
continuous one."""


@dataclass(frozen=True)
class BaselineArm:
    """The arm a contrast-level study's estimates are against."""

    treatment: str
    standard_error: float | None = None
    """The baseline arm's own standard error on the analysis scale: squared, it is the
    covariance of two of the study's contrasts. Required with two or more contrasts."""
    total: int | None = None
    """Participants, where reported (shown on the site, never pooled)."""


@dataclass(frozen=True)
class ArmContrast:
    """One arm's effect vs the baseline arm on the Outcome's analysis scale (the log odds
    ratio, the mean difference or the SMD), with its standard error."""

    treatment: str
    estimate: float
    standard_error: float
    total: int | None = None
    """Participants, where reported (shown on the site, never pooled)."""


@dataclass(frozen=True)
class ContrastData:
    """Contrast-level data (ADR-0017): a study's effect estimates instead of its arms, such
    as a crossover trial's paired estimate or a cluster trial's cluster-adjusted one."""

    baseline: BaselineArm
    contrasts: tuple[ArmContrast, ...]

    def __post_init__(self) -> None:
        if not self.contrasts:
            raise EvidenceError("contrast-level data needs at least one contrast")
        if len(set(self.treatments)) < len(self.treatments):
            raise EvidenceError(f"a Treatment appears twice in {list(self.treatments)}")
        for c in self.contrasts:
            if not math.isfinite(c.estimate):
                raise EvidenceError(f"{c.treatment}: the estimate must be a number")
            if not (math.isfinite(c.standard_error) and c.standard_error > 0):
                raise EvidenceError(
                    f"{c.treatment}: the standard error must be above 0, got {c.standard_error}"
                )
        for total in (self.baseline.total, *(c.total for c in self.contrasts)):
            if total is not None and total < 1:
                raise EvidenceError(f"total must be at least 1, got {total}")
        se = self.baseline.standard_error
        if se is None:
            if len(self.contrasts) > 1:
                raise EvidenceError(
                    "two or more contrasts need the baseline arm's standard error (their "
                    "covariance)"
                )
        elif not (math.isfinite(se) and 0 <= se < min(c.standard_error for c in self.contrasts)):
            raise EvidenceError(
                f"the baseline arm's standard error must be at least 0 and below every "
                f"contrast's, got {se}"
            )

    @property
    def treatments(self) -> tuple[str, ...]:
        """The baseline first, then the contrasts' Treatments in order."""
        return (self.baseline.treatment, *(c.treatment for c in self.contrasts))


OutcomeData = ArmData | ContrastData
"""One study's data for one Outcome: arm-level (the usual) or contrast-level."""


def treatments_of(data: OutcomeData) -> tuple[str, ...]:
    """The Treatments one study's data for one Outcome compares, in stored order."""
    if isinstance(data, ContrastData):
        return data.treatments
    return tuple(arm.treatment for arm in data)


StudyReport = Literal["journal_publication", "registry_result"]
"""Where an Included Study's data comes from. A Registry Result (results posted on
ClinicalTrials.gov) is replaced by its journal publication once that appears (ADR-0007)."""
STUDY_REPORTS: tuple[StudyReport, ...] = get_args(StudyReport)


NoDataReason = Literal["data-not-extractable", "unusable-design"]
"""Why an Outcome a study reports has no usable arm-level data."""


@dataclass(frozen=True)
class ReportedWithoutData:
    """An Outcome the study reports but cannot contribute to: it is listed on the site
    as included but not pooled, and left out of the pooled estimate."""

    reason: NoDataReason
    detail: str
    """One sentence for the reader, such as "Only a p-value is reported."."""


StudyDesign = Literal["parallel", "within-participant", "crossover", "cluster"]
STUDY_DESIGNS: tuple[StudyDesign, ...] = get_args(StudyDesign)

RoB2Level = Literal["low", "some-concerns", "high"]
ROB2_LEVELS: tuple[RoB2Level, ...] = get_args(RoB2Level)
RoB2Domain = Literal[
    "randomisation",
    "period_and_carryover",
    "deviations_from_intended_interventions",
    "missing_outcome_data",
    "measurement_of_the_outcome",
    "selection_of_the_reported_result",
]
"""The RoB 2 domains in the tool's order. Period and carryover is for crossover trials only."""
ROB2_DOMAINS: tuple[RoB2Domain, ...] = get_args(RoB2Domain)
ROB2_PARALLEL_DOMAINS: tuple[RoB2Domain, ...] = tuple(
    d for d in ROB2_DOMAINS if d != "period_and_carryover"
)
"""The five domains of RoB 2 for parallel-group trials."""


RoB1Level = Literal["low", "unclear", "high"]
ROB1_LEVELS: tuple[RoB1Level, ...] = get_args(RoB1Level)
RoB1Domain = Literal[
    "random_sequence_generation",
    "allocation_concealment",
    "blinding_of_participants_and_personnel",
    "blinding_of_outcome_assessment",
    "incomplete_outcome_data",
    "selective_reporting",
    "other_bias",
]
"""The domains of the original Cochrane risk of bias tool (RoB 1), in the tool's order."""
ROB1_DOMAINS: tuple[RoB1Domain, ...] = get_args(RoB1Domain)


@dataclass(frozen=True)
class DataSource:
    """Where one Outcome's numbers in a study came from."""

    file: str
    """Repository-relative path of the source, e.g. a Seed workbook in `seed-sources/`."""
    rows: tuple[int, ...]
    """Spreadsheet rows read (1-based, as the spreadsheet shows them)."""
    note: str | None = None
    """How the stored numbers were derived from the source, when not copied as they are."""


@dataclass(frozen=True)
class RoB1Judgement:
    """A Cochrane RoB 1 judgement for a whole study, per domain, as a Seed made it. Seeds
    assessed with RoB 1 (Drucker 2024) judged each study once, not each result."""

    domains: Mapping[str, RoB1Level]
    support: Mapping[str, str] = field(default_factory=dict)
    """The Seed's reason for each domain's judgement, keyed by domain, where it gave one."""
    source: DataSource | None = None
    """Where the judgements and their reasons were read."""

    @property
    def overall(self) -> RoB1Level:
        """The study's overall risk of bias by the Cochrane Handbook's rule (v5.1, 8.7): high
        if any domain is high, low only if every domain is judged low, otherwise unclear."""
        levels = [self.domains.get(d) for d in ROB1_DOMAINS]
        if "high" in levels:
            return "high"
        return "low" if all(level == "low" for level in levels) else "unclear"


@dataclass(frozen=True)
class RoB2Judgement:
    """A RoB 2 judgement for one study result: overall, and per domain."""

    overall: RoB2Level
    domains: Mapping[str, RoB2Level]
    overall_derived: bool = False
    """True when the source gave only the domains and `overall` was worked out from them by
    the source's own rule, rather than given."""
    support: Mapping[str, str] = field(default_factory=dict)
    """The reason for each domain's judgement, keyed by domain, where the judge gave one
    (the pipeline always does)."""
    overall_support: str | None = None
    """The reason for the overall judgement, where the judge gave one."""


RoBJudgement = RoB2Judgement | RoB1Judgement
"""A risk of bias judgement by either tool."""

SourceKind = Literal["registry_results", "pmc_xml", "open_access_pdf", "abstract"]
"""Where the text an extraction read came from, best first (#14): posted registry
results, PubMed Central's open-access XML, an open-access PDF, the abstract."""
SOURCE_KINDS: tuple[SourceKind, ...] = get_args(SourceKind)


@dataclass(frozen=True)
class ExtractionProvenance:
    """How the daily pipeline made an Included Study: which screened record, from which
    source text, and which Pipeline Version extracted its data."""

    record: str
    """The Screening Ledger record the study was included from, such as `pubmed:39018058`."""
    source_kind: SourceKind
    source_ref: str
    """Where that source is, such as `NCT06130566` or `pubmed:39018058`."""
    extracted_on: date
    pipeline_version: str
    model: str
    """The model that actually answered, as the API reported it."""
    notes: Mapping[str, str] = field(default_factory=dict)
    """How a design rule changed an Outcome's numbers from what the source reports, keyed
    by Outcome id, such as the design effect and the ICC it assumed (ADR-0006)."""


@dataclass(frozen=True)
class IncludedStudy:
    id: str
    label: str
    outcomes: Mapping[str, OutcomeData]
    """Data for each Outcome the study reports, keyed by Outcome id: arm-level data of the
    Outcome's kind, or contrast-level data. A study enters these Outcomes and no others."""
    reported_without_data: Mapping[str, ReportedWithoutData] = field(default_factory=dict)
    """Outcomes the study reports without usable data, keyed by Outcome id. Never also
    in `outcomes`."""
    pmid: str | None = None
    """The journal publication's PMID, which the daily retraction check looks up."""
    doi: str | None = None
    registry_ids: tuple[str, ...] = ()
    """Trial registry IDs (such as NCT numbers): one trial's patients are counted once, and a
    new record sharing one with a journal publication is escalated (#17)."""
    report: StudyReport = "journal_publication"
    design: StudyDesign | None = None
    sources: Mapping[str, DataSource] = field(default_factory=dict)
    """Where each Outcome's data came from, keyed by Outcome id."""
    rob2: Mapping[str, RoB2Judgement] = field(default_factory=dict)
    """RoB 2 per Outcome, keyed by Outcome id. Seed studies carry the Seed's judgements."""
    rob1: RoB1Judgement | None = None
    """The study's RoB 1 judgement, for a Seed that assessed bias with RoB 1."""
    extraction: ExtractionProvenance | None = None
    """None for studies entered by hand, such as a Seed's."""
    age_group: AgeGroup | None = None
    """The trial's age group, as extraction judged it; None when not recorded."""
    ages: str | None = None
    """The trial's ages as its source states them, such as "6 to 11 years"."""

    def risk_of_bias(self, outcome_id: str) -> "RoBJudgement | None":
        """The judgement for the study's result on the Outcome: its RoB 2 for that Outcome,
        which is specific to the result, else the Seed's RoB 1 for the whole study; None
        until it is assessed."""
        return self.rob2.get(outcome_id, self.rob1)

    @property
    def record(self) -> str | None:
        """The Screening Ledger record it was extracted from; None if entered by hand."""
        return None if self.extraction is None else self.extraction.record


RecordKind = Literal["journal_article", "preprint", "registry_result"]
"""What a screened record reports (ADR-0007). The same values as `search.RecordKind`."""
RECORD_KINDS: tuple[RecordKind, ...] = get_args(RecordKind)


def study_report(record_kind: RecordKind) -> StudyReport:
    """What a study extracted from a record of `record_kind` is: a Registry Result, or a
    journal publication (a preprint never reaches extraction), whatever text was read."""
    return "registry_result" if record_kind == "registry_result" else "journal_publication"


ExclusionRule = Literal["preprint"]
"""Fixed rules that exclude a record before any model sees it."""
EXCLUSION_RULES: tuple[ExclusionRule, ...] = get_args(ExclusionRule)
TriageDecision = Literal["pass", "exclude"]
EligibilityDecision = Literal["include", "exclude", "uncertain"]
TRIAGE_DECISIONS: tuple[TriageDecision, ...] = get_args(TriageDecision)
ELIGIBILITY_DECISIONS: tuple[EligibilityDecision, ...] = get_args(EligibilityDecision)
ExclusionCategory = Literal[
    "not_randomised",
    "wrong_population",
    "wrong_intervention",
    "wrong_comparator",
    "no_eligible_outcome",
    "not_a_trial_report",
    "other",
]
EXCLUSION_CATEGORIES: tuple[ExclusionCategory, ...] = get_args(ExclusionCategory)


@dataclass(frozen=True)
class DateRange:
    """Inclusive range of dates."""

    start: date
    end: date


@dataclass(frozen=True)
class ScreenedRecord:
    """What the Screening Ledger keeps about a search hit: who it is, not its full text."""

    id: str
    """`<source>:<source's own id>`, such as `pubmed:39018058`. Unique within a ledger."""
    source: str
    title: str
    entry_date: date
    pmid: str | None
    doi: str | None
    registry_ids: tuple[str, ...]
    kind: RecordKind = "journal_article"


@dataclass(frozen=True)
class RuleExclusion:
    """A record excluded by a fixed rule, such as "preprints are never evidence"."""

    rule: ExclusionRule
    reason: str


@dataclass(frozen=True)
class TriageJudgement:
    """The high-recall first pass on title and abstract."""

    decision: TriageDecision
    reason: str
    model: str


@dataclass(frozen=True)
class EligibilityJudgement:
    """The eligibility decision against the Living Meta-analysis's eligibility rule."""

    decision: EligibilityDecision
    exclusion_category: ExclusionCategory | None
    """Set only when `decision` is `exclude`."""
    reason: str
    model: str


@dataclass(frozen=True)
class LedgerEntry:
    """One screened record in the Screening Ledger, with every decision made on it."""

    record: ScreenedRecord
    search_window: DateRange
    """The entry-date window of the search that found the record."""
    screened_on: date
    pipeline_version: str
    triage: TriageJudgement | None
    """None when a fixed rule excluded the record before any model saw it."""
    eligibility: EligibilityJudgement | None
    """None when a rule or triage excluded the record."""
    rule_exclusion: RuleExclusion | None = None

    def __post_init__(self) -> None:
        if (self.triage is None) == (self.rule_exclusion is None):
            raise ValueError(f"{self.record.id}: either a rule or triage decides first")
        passed = self.triage is not None and self.triage.decision == "pass"
        if passed != (self.eligibility is not None):
            raise ValueError(f"{self.record.id}: eligibility is judged when triage passes")

    @property
    def final_decision(self) -> EligibilityDecision:
        return "exclude" if self.eligibility is None else self.eligibility.decision


def without_superseded_registry_results(
    studies: Iterable[IncludedStudy],
) -> tuple[IncludedStudy, ...]:
    """`studies` less each Registry Result that shares a registry ID with a journal
    publication among them: the publication replaces it, so its patients count once."""
    studies = tuple(studies)
    published = {i for s in studies if s.report == "journal_publication" for i in s.registry_ids}
    return tuple(
        s for s in studies if s.report != "registry_result" or not published & set(s.registry_ids)
    )


EscalationTrigger = Literal[
    "uncertain_eligibility",
    "shared_registry_id",
    "retraction",
    "expression_of_concern",
    "new_inconsistency",
    "outcome_mismatch",
]
ESCALATION_TRIGGERS: tuple[EscalationTrigger, ...] = get_args(EscalationTrigger)
LeftOutReason = Literal["held-for-maintainer", "excluded-by-maintainer", "other-age-group"]
"""Why no Outcome pools an Included Study, whatever data it has (`EvidenceState.left_out`)."""
LEFT_OUT_REASONS: tuple[LeftOutReason, ...] = get_args(LeftOutReason)
HumanDecision = Literal["include", "exclude", "map"]
HUMAN_DECISIONS: tuple[HumanDecision, ...] = get_args(HumanDecision)


@dataclass(frozen=True)
class OutcomeMismatch:
    """Arm-level data extraction found for an Outcome that the source may define
    differently (another timepoint, threshold or measure), so it is not pooled unless the
    Maintainer says where it belongs."""

    outcome: str
    """The Outcome it is closest to."""
    reported_as: str
    """What the source reports, in its own words."""
    why: str
    """Why it may not match the Outcome's definition."""
    arms: ArmData
    """Of the kind of `outcome`: only an Outcome of that kind can take it."""
    note: str | None = None
    """How `arms` differ from what the source reports (a design rule, a derived SD), as
    the study's provenance states it once the Maintainer places them."""


@dataclass(frozen=True)
class Resolution:
    """The Maintainer's decision on an Escalation, as recorded from the issue tracker."""

    decision: HumanDecision
    """`include` keeps (or admits) the subject; `exclude` leaves it out of every Outcome.
    On an Outcome definition mismatch they apply to the mismatched data only: `include`
    pools it in the Outcome it was found for, `map` in the `target` Outcome, and
    `exclude` leaves it out while the study enters the Outcomes it reports cleanly."""
    decided_by: str
    decided_on: date
    source: str
    """Where the decision was made, such as the URL of the issue comment."""
    recorded_on: date
    """The run that recorded the decision, and from which it applies."""
    target: str | None = None
    """The Outcome id that a `map` decision names, and None for any other decision."""

    def __post_init__(self) -> None:
        if (self.decision == "map") != (self.target is not None):
            raise ValueError("a target is given with a map decision, and only with one")


@dataclass(frozen=True)
class Escalation:
    """A dilemma the automation may not resolve on its own, raised to the Maintainer.

    Its subject is held out of every Outcome until every Escalation on it is resolved.
    """

    trigger: EscalationTrigger
    subject: str
    """A Screening Ledger record id (`pubmed:123`) or an Included Study id, by trigger."""
    subject_title: str
    raised_on: date
    evidence_seen: str
    """What the automation saw that raised it, in a sentence or two."""
    issue: int | None = None
    """The issue-tracker number, once the issue is opened."""
    resolution: Resolution | None = None
    mismatches: tuple[OutcomeMismatch, ...] = ()
    """On an Outcome definition mismatch, the data the Maintainer decides about, kept so
    their decision applies to exactly the numbers they saw."""
    map_targets: tuple[str, ...] = ()
    """On an Outcome definition mismatch of one Outcome's data, the Outcomes a `map`
    decision may name: those the study reports nothing for as defined, so a map never
    overwrites good data."""

    def __post_init__(self) -> None:
        if bool(self.mismatches) != (self.trigger == "outcome_mismatch"):
            raise ValueError("an Outcome definition mismatch, and only one, names its data")
        if self.map_targets and len(self.mismatches) != 1:
            raise ValueError("only the data of a single Outcome can be mapped elsewhere")

    @property
    def decides_inclusion(self) -> bool:
        """Whether its decision includes or excludes the subject. An Outcome definition
        mismatch decides only where the mismatched data goes."""
        return self.trigger != "outcome_mismatch"

    @property
    def id(self) -> str:
        """Stable across runs, so the same trigger on the same subject is raised once."""
        subject = "".join(c if c.isalnum() or c in ".-" else "-" for c in self.subject)
        return f"{self.trigger.replace('_', '-')}--{subject}"

    @property
    def is_open(self) -> bool:
        return self.resolution is None


@dataclass(frozen=True)
class UpdateNote:
    """What one update changed and why. The facts are written by code from the difference
    between versions; the prose (two or three sentences) may state only those facts."""

    version: str
    """The id of the dated version this update published, such as `2026-12-03`."""
    date: date
    facts: tuple[str, ...]
    prose: str
    prose_by: str
    """The model that wrote the prose, or `code` when the model's prose was not usable."""
    pipeline_version: str
    pending_human_check: bool = False
    """A Conclusion Flip: the update moved a conclusion, so it is marked until a human checks."""


@dataclass(frozen=True)
class EvidenceUpdate:
    """Everything one update writes, all at once (ADR-0011)."""

    studies: tuple[IncludedStudy, ...]
    note: UpdateNote
    snapshot: Mapping[str, object]
    """The frozen site snapshot of the new version, already checked against the schema."""
    treatments: tuple[Treatment, ...] = ()
    """Treatments created by this update for drugs new to the network (ADR-0012)."""
    source_texts: Mapping[str, str] = field(default_factory=dict)
    """The text each new extracted study was read from, by study id (#14). Every study
    with extraction provenance needs one."""


@dataclass(frozen=True)
class PublishedEstimate:
    """One pooled estimate as the Seed printed it: a ratio vs the reference and its 95%
    interval, kept as text so the printed precision is known."""

    treatment: str
    estimate: str
    lower: str
    upper: str


@dataclass(frozen=True)
class ReproducedEstimate:
    published: PublishedEstimate
    estimate: float | None
    """Ours, on the ratio scale; None when our network has no estimate for the Treatment."""
    lower: float | None
    upper: float | None
    matches: bool


@dataclass(frozen=True)
class ReproducedRank:
    """One Treatment's SUCRA as the Seed printed it, against ours."""

    treatment: str
    published: str
    ours: float | None
    """None when our network has no ranking for the Treatment."""
    matches: bool


@dataclass(frozen=True)
class Trace:
    """Why some of an Outcome's estimates do not reproduce the Seed's: what was found, with
    its evidence. It explains only the Treatments it names, so an estimate that stops
    matching later is not covered by an old trace."""

    why: str
    treatments: tuple[str, ...]


@dataclass(frozen=True)
class OutcomeReproduction:
    outcome: str
    source: str
    """The Seed's results file, relative to the repository root."""
    estimates: tuple[ReproducedEstimate, ...]
    trace: Trace | None = None
    ranks: tuple[ReproducedRank, ...] = ()
    """The Seed's printed rankings (SUCRA), where it published them."""
    not_published: str | None = None
    """Set when the Seed published no results for the Outcome: what it says instead. There
    is then nothing to compare, and the Outcome rests on the loaded data alone."""

    def __post_init__(self) -> None:
        if self.not_published is not None and (self.estimates or self.ranks or self.trace):
            raise EvidenceError(
                f"{self.outcome}: the Seed published no results, so there is nothing to compare"
            )

    @property
    def matched(self) -> int:
        return sum(e.matches for e in self.estimates) + sum(r.matches for r in self.ranks)

    @property
    def total(self) -> int:
        return len(self.estimates) + len(self.ranks)

    @property
    def untraced(self) -> tuple[str, ...]:
        """The Treatments whose estimates or rankings do not match and that no trace
        explains."""
        traced = set(self.trace.treatments) if self.trace else set()
        differing = [e.published.treatment for e in self.estimates if not e.matches]
        differing += [r.treatment for r in self.ranks if not r.matches]
        return tuple(dict.fromkeys(t for t in differing if t not in traced))

    @property
    def accounted_for(self) -> bool:
        """Every estimate and ranking matches, or its mismatch is traced."""
        return not self.untraced


@dataclass(frozen=True)
class SeedReproduction:
    """The Seed's published pooled estimates against ours, fitted from the loaded data
    (#9). A Living Meta-analysis built from a Seed goes live only once every Outcome is
    accounted for."""

    run_on: date
    tolerance: str
    """How a match is judged, in words, for the page."""
    outcomes: tuple[OutcomeReproduction, ...]

    @property
    def accounted_for(self) -> bool:
        return all(o.accounted_for for o in self.outcomes)


@dataclass(frozen=True)
class EvidenceState:
    definition: LivingMetaAnalysisDefinition
    studies: tuple[IncludedStudy, ...]
    screening_ledger: tuple[LedgerEntry, ...] = ()
    update_notes: tuple[UpdateNote, ...] = ()
    """Oldest first, one per published version."""
    escalations: tuple[Escalation, ...] = ()
    seed_reproduction: SeedReproduction | None = None

    @property
    def ready_to_publish(self) -> bool:
        """A Living Meta-analysis built from a Seed goes on the site only once the
        Maintainer has signed off the loaded Seed data and its Seed Reproduction accounts
        for every published estimate (#9, ADR-0012). A Proof of Concept stays off the site
        until it is registered on PROSPERO (ADR-0021)."""
        return self.seed_checked and self.definition.registration != "proof-of-concept"

    @property
    def go_live_blockers(self) -> tuple[str, ...]:
        """What still stands before the first daily run, in launch order (spec #1, launch
        procedure): the Seed data checked by hand and signed off, Seed Reproduction passed,
        the PROSPERO registration (or a proof-of-concept start, ADR-0021), and a Search
        Strategy to run. Empty once Live (ADR-0016).
        Made-up Living Meta-analyses are never Live."""
        definition = self.definition
        if definition.purpose == "skeleton":
            return ("it is a Skeleton Living Meta-analysis, made up to test the plumbing",)
        if definition.purpose == "benchmark":
            return ("it is a Benchmark Living Meta-analysis, made up for Dummy Studies",)
        blockers = list(self._seed_blockers)
        if definition.registration == "unregistered":
            blockers.append("no PROSPERO registration or proof-of-concept start is recorded")
        if definition.search is None:
            blockers.append("it has no Search Strategy")
        return tuple(blockers)

    @property
    def _seed_blockers(self) -> tuple[str, ...]:
        """What keeps a Seed's loaded data off the site: launch procedure steps 3 and 4."""
        seed = self.definition.seed
        if seed is None:
            return ()
        blockers = []
        if seed.data_signed_off is None:
            blockers.append("the Maintainer has not signed off the loaded Seed data")
        if self.seed_reproduction is None:
            blockers.append("Seed Reproduction has not been run")
        elif not self.seed_reproduction.accounted_for:
            blockers.append("Seed Reproduction has mismatches that are not traced")
        return tuple(blockers)

    @property
    def studies_found_by_search(self) -> tuple[IncludedStudy, ...]:
        """The Included Studies the pipeline extracted from records its search found, as
        opposed to the Seed's own studies."""
        return tuple(study for study in self.studies if study.extraction is not None)

    @property
    def seed_checked(self) -> bool:
        """The Maintainer has signed off the loaded Seed data and its Seed Reproduction
        accounts for every published estimate (launch procedure steps 3 and 4). True for a
        Living Meta-analysis without a Seed."""
        return not self._seed_blockers

    @property
    def awaiting_inclusion(self) -> tuple[LedgerEntry, ...]:
        """Eligible records that no Included Study has been made from yet, in ledger order.

        A Registry Result whose trial's journal publication is already included is not
        waiting: the publication replaced it (ADR-0007)."""
        included = {s.extraction.record for s in self.studies if s.extraction is not None}
        published = {
            i for s in self.studies if s.report == "journal_publication" for i in s.registry_ids
        }
        return tuple(
            entry
            for entry in self.screening_ledger
            if entry.record.id not in included
            # Held for the Maintainer (an open Escalation) reads as `uncertain` until decided.
            and self.decision_for(entry.record.id) == "include"
            and not (
                entry.record.kind == "registry_result"
                and published.intersection(entry.record.registry_ids)
            )
        )

    def next_version(self, today: date) -> str:
        """The id of a version published `today`: the date, with `-2`, `-3`... for a second
        or third update the same day."""
        taken = {note.version for note in self.update_notes}
        version, n = today.isoformat(), 1
        while version in taken:
            n += 1
            version = f"{today.isoformat()}-{n}"
        return version

    @property
    def searched_through(self) -> date | None:
        """End of the latest search window that found a record now in the Screening Ledger,
        or None before the first one. Every entry date before that window has been searched;
        the window itself may have been cut short by a failure, so the next search reaches
        a full window back (ADR-0005)."""
        return max((e.search_window.end for e in self.screening_ledger), default=None)

    def studies_reporting(self, outcome_id: str) -> tuple[IncludedStudy, ...]:
        """The studies with data for `outcome_id`: the ones that enter its network."""
        return tuple(s for s in self.studies if outcome_id in s.outcomes)

    def reported_without_data(
        self, outcome_id: str
    ) -> tuple[tuple[IncludedStudy, ReportedWithoutData], ...]:
        """The studies that report `outcome_id` but have no usable data for it."""
        return tuple(
            (s, s.reported_without_data[outcome_id])
            for s in self.studies
            if outcome_id in s.reported_without_data
        )

    def with_treatments(self, treatments: Iterable[Treatment]) -> "EvidenceState":
        """The state after adding Treatments for drugs new to the network (ADR-0012)."""
        return replace(self, definition=self.definition.with_treatments(treatments))

    def with_studies(self, studies: Iterable[IncludedStudy]) -> "EvidenceState":
        """The state after including `studies`, in order, so that no trial's patients are
        ever counted twice (ADR-0007).

        A journal publication sharing a registry ID with an included Registry Result
        replaces it. Any other shared registry ID, or a study id already used, raises
        `EvidenceError`: a Registry Result never replaces anything, and two reports of one
        trial need a human (an Escalation, #17), unless the Maintainer has already decided
        that the study is a separate trial.
        """
        included = list(self.studies)
        for study in studies:
            if any(s.id == study.id for s in included):
                raise EvidenceError(f"study {study.id} is already included")
            overlapping = [
                s
                for s in included
                if set(s.registry_ids) & set(study.registry_ids) and not self._separate_trial(study)
            ]
            replaceable = study.report == "journal_publication" and all(
                s.report == "registry_result" for s in overlapping
            )
            if overlapping and not replaceable:
                shared = {i for s in overlapping for i in s.registry_ids} & set(study.registry_ids)
                raise EvidenceError(
                    f"study {study.id} shares registry ID {', '.join(sorted(shared))} with "
                    f"Included Study {', '.join(s.id for s in overlapping)}; its patients "
                    "would be counted twice"
                )
            included.append(study)
        return replace(self, studies=without_superseded_registry_results(included))

    def pooled_studies(self, outcome_id: str) -> tuple[IncludedStudy, ...]:
        """The Included Studies that enter this Outcome's estimates: those reporting it,
        less any the Living Meta-analysis leaves out (`left_out`)."""
        return tuple(s for s in self.studies_reporting(outcome_id) if self.left_out(s) is None)

    def left_out(self, study: IncludedStudy) -> LeftOutReason | None:
        """Why no Outcome pools `study` whatever its data, or None: an open Escalation holds
        it, the Maintainer excluded it, or it is a trial of an age group the Living
        Meta-analysis doesn't analyse (#121), in that order."""
        if self.is_held(study.id):
            return "held-for-maintainer"
        if self.human_decision(study.id) == "exclude":
            return "excluded-by-maintainer"
        if not self.definition.analyses(study):
            return "other-age-group"
        return None

    def is_held(self, subject: str) -> bool:
        """True while any Escalation on this record or study is unresolved."""
        return any(e.is_open for e in self._escalations_by_subject.get(subject, ()))

    def human_decision(self, subject: str) -> Literal["include", "exclude"] | None:
        """The Maintainer's decision once every Escalation on `subject` is resolved: `exclude`
        if any resolution excluded it. None while held, or if it was never escalated.
        An Outcome definition mismatch decides where data goes, not this."""
        escalations = self._escalations_by_subject.get(subject, ())
        if not escalations or any(e.is_open for e in escalations):
            return None
        excluded = any(
            e.decides_inclusion and e.resolution and e.resolution.decision == "exclude"
            for e in escalations
        )
        return "exclude" if excluded else "include"

    @property
    def as_last_published(self) -> "EvidenceState":
        """The evidence as the last published version saw it: its studies, with each
        Escalation as it stood that day (none raised or decided later). Studies only enter
        by a published update, so the studies are unchanged. Comparing with this, rather
        than with the start of a run, a hold or decision saved by a run that then failed is
        still published by the next one. Dates are days, so a decision recorded by a second
        run on the day of a version waits for the version of a later change."""
        if not self.update_notes:
            return replace(self, escalations=())
        published = self.update_notes[-1].date
        return replace(
            self,
            escalations=tuple(
                e
                if e.resolution is None or e.resolution.recorded_on <= published
                else replace(e, resolution=None)
                for e in self.escalations
                if e.raised_on <= published
            ),
        )

    def resolved_escalations(self, subject: str) -> tuple[Escalation, ...]:
        """The Escalations on `subject` the Maintainer has decided, oldest first."""
        return tuple(e for e in self._escalations_by_subject.get(subject, ()) if not e.is_open)

    def decision_for(self, record_id: str) -> EligibilityDecision:
        """A screened record's eligibility as it now stands: `uncertain` while held for the
        Maintainer, then their decision, and otherwise the ledger's own decision. The record
        must be in the Screening Ledger (`KeyError` otherwise)."""
        if self.is_held(record_id):
            return "uncertain"
        return self.human_decision(record_id) or self._ledger_by_record[record_id].final_decision

    def _separate_trial(self, study: IncludedStudy) -> bool:
        """The Maintainer decided that `study`'s record is a separate trial from the
        Included Study it shares a registry ID with."""
        return any(
            e.trigger == "shared_registry_id" and e.resolution.decision == "include"
            for e in self.resolved_escalations(study.record or "")
            if e.resolution is not None
        )

    @cached_property
    def _escalations_by_subject(self) -> Mapping[str, tuple[Escalation, ...]]:
        by_subject: dict[str, list[Escalation]] = {}
        for escalation in self.escalations:
            by_subject.setdefault(escalation.subject, []).append(escalation)
        return {subject: tuple(found) for subject, found in by_subject.items()}

    @cached_property
    def _ledger_by_record(self) -> Mapping[str, LedgerEntry]:
        return {entry.record.id: entry for entry in self.screening_ledger}
