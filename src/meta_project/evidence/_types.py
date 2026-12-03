"""The evidence state of one Living Meta-analysis, as read from the evidence store."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from functools import cached_property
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
    pmid: str | None = None
    """The journal publication's PMID, which the daily retraction check looks up."""
    registry_ids: tuple[str, ...] = ()
    """Trial registry IDs, such as NCT numbers. A new record sharing one is escalated."""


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


EscalationTrigger = Literal[
    "uncertain_eligibility",
    "shared_registry_id",
    "retraction",
    "expression_of_concern",
]
ESCALATION_TRIGGERS: tuple[EscalationTrigger, ...] = get_args(EscalationTrigger)
HumanDecision = Literal["include", "exclude"]
HUMAN_DECISIONS: tuple[HumanDecision, ...] = get_args(HumanDecision)


@dataclass(frozen=True)
class Resolution:
    """The Maintainer's decision on an Escalation, as recorded from the issue tracker."""

    decision: HumanDecision
    """`include` keeps (or admits) the subject; `exclude` leaves it out of every Outcome."""
    decided_by: str
    decided_on: date
    source: str
    """Where the decision was made, such as the URL of the issue comment."""
    recorded_on: date
    """The run that recorded the decision, and from which it applies."""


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

    @property
    def id(self) -> str:
        """Stable across runs, so the same trigger on the same subject is raised once."""
        subject = "".join(c if c.isalnum() or c in ".-" else "-" for c in self.subject)
        return f"{self.trigger.replace('_', '-')}--{subject}"

    @property
    def is_open(self) -> bool:
        return self.resolution is None


@dataclass(frozen=True)
class EvidenceState:
    definition: LivingMetaAnalysisDefinition
    studies: tuple[IncludedStudy, ...]
    screening_ledger: tuple[LedgerEntry, ...] = ()
    escalations: tuple[Escalation, ...] = ()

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

    def pooled_studies(self, outcome_id: str) -> tuple[IncludedStudy, ...]:
        """The Included Studies that enter this Outcome's estimates: those reporting it,
        less any held by an open Escalation or excluded by the Maintainer."""
        return tuple(
            s
            for s in self.studies_reporting(outcome_id)
            if not self.is_held(s.id) and self.human_decision(s.id) != "exclude"
        )

    def is_held(self, subject: str) -> bool:
        """True while any Escalation on this record or study is unresolved."""
        return any(e.is_open for e in self._escalations_by_subject.get(subject, ()))

    def human_decision(self, subject: str) -> HumanDecision | None:
        """The Maintainer's decision once every Escalation on `subject` is resolved: `exclude`
        if any resolution excluded it. None while held, or if it was never escalated."""
        resolutions = [e.resolution for e in self._escalations_by_subject.get(subject, ())]
        if not resolutions or None in resolutions:
            return None
        return "exclude" if any(r and r.decision == "exclude" for r in resolutions) else "include"

    def decision_for(self, record_id: str) -> EligibilityDecision:
        """A screened record's eligibility as it now stands: `uncertain` while held for the
        Maintainer, then their decision, and otherwise the ledger's own decision. The record
        must be in the Screening Ledger (`KeyError` otherwise)."""
        if self.is_held(record_id):
            return "uncertain"
        return self.human_decision(record_id) or self._ledger_by_record[record_id].final_decision

    @cached_property
    def _escalations_by_subject(self) -> Mapping[str, tuple[Escalation, ...]]:
        by_subject: dict[str, list[Escalation]] = {}
        for escalation in self.escalations:
            by_subject.setdefault(escalation.subject, []).append(escalation)
        return {subject: tuple(found) for subject, found in by_subject.items()}

    @cached_property
    def _ledger_by_record(self) -> Mapping[str, LedgerEntry]:
        return {entry.record.id: entry for entry in self.screening_ledger}
