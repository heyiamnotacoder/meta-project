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
class FrequentistAnalysis:
    """Analysed like a frequentist Seed (`netmeta`-style)."""

    effects: Effects

    @property
    def framework(self) -> Literal["frequentist"]:
        return "frequentist"


@dataclass(frozen=True)
class BayesianAnalysis:
    """Analysed like a Bayesian Seed (`gemtc`), with a fixed random seed (ADR-0002)."""

    effects: Effects
    seed: int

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
    search: SearchStrategy | None = None
    """None until the Living Meta-analysis is searched daily."""

    @property
    def framework(self) -> Literal["frequentist", "bayesian"]:
        return self.analysis.framework

    @property
    def effects(self) -> Effects:
        return self.analysis.effects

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
