"""The evidence state of one Living Meta-analysis, as read from the evidence store."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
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


SourceKind = Literal["registry_results", "abstract"]
"""Where the text an extraction read came from. Full text (#14) adds kinds here."""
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
    pmid: str | None = None
    doi: str | None = None
    registry_ids: tuple[str, ...] = ()
    extraction: ExtractionProvenance | None = None
    """None for studies entered by hand, such as a Seed's."""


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


@dataclass(frozen=True)
class EvidenceUpdate:
    """Everything one update writes, all at once (ADR-0007)."""

    studies: tuple[IncludedStudy, ...]
    note: UpdateNote
    snapshot: Mapping[str, object]
    """The frozen site snapshot of the new version, already checked against the schema."""


@dataclass(frozen=True)
class EvidenceState:
    definition: LivingMetaAnalysisDefinition
    studies: tuple[IncludedStudy, ...]
    screening_ledger: tuple[LedgerEntry, ...] = ()
    update_notes: tuple[UpdateNote, ...] = ()
    """Oldest first, one per published version."""

    @property
    def awaiting_inclusion(self) -> tuple[LedgerEntry, ...]:
        """Eligible records that no Included Study has been made from yet, in ledger order."""
        included = {s.extraction.record for s in self.studies if s.extraction is not None}
        return tuple(
            entry
            for entry in self.screening_ledger
            if entry.final_decision == "include" and entry.record.id not in included
        )

    def with_studies(self, studies: Iterable[IncludedStudy]) -> "EvidenceState":
        """The state after including `studies`. A study id already in use is an error."""
        new = tuple(studies)
        ids = [s.id for s in (*self.studies, *new)]
        if duplicate := next((i for i in ids if ids.count(i) > 1), None):
            raise EvidenceError(f"study {duplicate} would be included twice")
        return replace(self, studies=(*self.studies, *new))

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
