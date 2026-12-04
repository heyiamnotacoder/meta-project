"""The evidence state of one Living Meta-analysis, as read from the evidence store."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Literal, get_args

Effects = Literal["common", "random"]
Direction = Literal["higher", "lower"]


class EvidenceError(ValueError):
    """An evidence file is missing, malformed or inconsistent with its definition."""


@dataclass(frozen=True)
class Treatment:
    id: str
    name: str


@dataclass(frozen=True)
class Outcome:
    id: str
    name: str
    kind: Literal["binary"]
    effect_measure: Literal["OR"]
    better: Direction
    """Whether a higher or a lower effect measure is better for patients (for rankings)."""


@dataclass(frozen=True)
class SearchStrategy:
    """The saved database queries of one Living Meta-analysis, one per searched source."""

    seed_last_search: date
    """The Seed Meta-analysis's last search date, where the first search window starts."""
    queries: Mapping[str, str]
    """Query text keyed by source name, such as `pubmed`."""


Republish = Literal["arm-level", "derived-estimates-only"]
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
    framework: Literal["frequentist"]
    effects: Effects
    reference_treatment: str
    treatments: tuple[Treatment, ...]
    outcomes: tuple[Outcome, ...]
    eligibility_rule: str | None = None
    """What a study must be to be included. Required once there is a Search Strategy."""
    search: SearchStrategy | None = None
    """None until the Living Meta-analysis is searched daily."""
    seed: SeedMetaAnalysis | None = None
    """None for a Living Meta-analysis without a Seed (the Skeleton)."""

    @property
    def ready_to_publish(self) -> bool:
        """A Living Meta-analysis built from a Seed goes on the site only once the
        Maintainer has signed off the Seed data loaded into the evidence store (#9)."""
        return self.seed is None or self.seed.data_signed_off is not None

    def treatment(self, treatment_id: str) -> Treatment:
        return next(t for t in self.treatments if t.id == treatment_id)


@dataclass(frozen=True)
class ArmCount:
    """Binary arm-level data: `events` of `total` participants on one Treatment."""

    treatment: str
    events: int
    total: int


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
class RoB2Judgement:
    """A RoB 2 judgement for one study result: overall, and per domain."""

    overall: RoB2Level
    domains: Mapping[str, RoB2Level]


@dataclass(frozen=True)
class IncludedStudy:
    id: str
    label: str
    outcomes: Mapping[str, tuple[ArmCount, ...]]
    """Arm-level data for each Outcome the study reports, keyed by Outcome id. A study
    enters these Outcomes and no others."""
    reported_without_data: Mapping[str, ReportedWithoutData] = field(default_factory=dict)
    """Outcomes the study reports without usable data, keyed by Outcome id. Never also
    in `outcomes`."""
    """Arm-level data for each Outcome the study reports, keyed by Outcome id."""
    design: StudyDesign | None = None
    sources: Mapping[str, DataSource] = field(default_factory=dict)
    """Where each Outcome's arm-level data came from, keyed by Outcome id."""
    rob2: Mapping[str, RoB2Judgement] = field(default_factory=dict)
    """RoB 2 per Outcome, keyed by Outcome id. Seed studies carry the Seed's judgements."""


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
    triage: TriageJudgement
    eligibility: EligibilityJudgement | None
    """None when triage excluded the record."""

    @property
    def final_decision(self) -> EligibilityDecision:
        return "exclude" if self.eligibility is None else self.eligibility.decision


@dataclass(frozen=True)
class EvidenceState:
    definition: LivingMetaAnalysisDefinition
    studies: tuple[IncludedStudy, ...]
    screening_ledger: tuple[LedgerEntry, ...] = ()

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
