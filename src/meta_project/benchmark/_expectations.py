"""The known correct outcome of a Dummy Study, and how to read it off the run (ticket #21).

Each `Expectation` reads what one stage of the pipeline left in the scratch evidence store:
the Screening Ledger, the Escalations, the Included Study that extraction wrote, or the
analysis the site would publish from it.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from typing import Protocol

from meta_project import pipeline
from meta_project.evidence import (
    ArmCount,
    ArmMean,
    ContrastData,
    EligibilityDecision,
    EscalationTrigger,
    EvidenceState,
    ExclusionRule,
    IncludedStudy,
    LedgerEntry,
    StudyReport,
)
from meta_project.reporting import AnalysedLivingMetaAnalysis, UnpooledReason


@dataclass(frozen=True)
class Observation:
    passed: bool
    observed: str
    """What happened, in the same terms as `Expectation.expected`."""
    detail: str
    """Why, as the pipeline recorded it (such as the model's reason)."""


_NOT_SCREENED = Observation(False, "not screened", "The record never reached screening.")


@dataclass(frozen=True)
class DummyStudyRun:
    """What one Dummy Study's run left behind."""

    state: EvidenceState
    record_id: str
    waiting: Mapping[str, str]
    """Eligible records the run could not include, by record id, with why."""

    @property
    def ledger_entry(self) -> LedgerEntry | None:
        return next((e for e in self.state.screening_ledger if e.record.id == self.record_id), None)

    @cached_property
    def analysis(self) -> AnalysedLivingMetaAnalysis:
        """Every Outcome's network as the site would publish it after the run."""
        return pipeline.analyse(self.state)

    @property
    def included_study(self) -> IncludedStudy | None:
        return next(
            (
                s
                for s in self.state.studies
                if s.extraction is not None and s.extraction.record == self.record_id
            ),
            None,
        )

    @staticmethod
    def not_screened() -> Observation:
        return _NOT_SCREENED

    def not_included(self) -> Observation:
        """The observation when the record never became an Included Study."""
        held = [e for e in self.state.escalations if e.subject == self.record_id and e.is_open]
        if held:
            triggers = ", ".join(e.trigger for e in held)
            return Observation(False, f"not included (held: {triggers})", held[0].evidence_seen)
        if self.record_id in self.waiting:
            return Observation(False, "not included (waiting)", self.waiting[self.record_id])
        entry = self.ledger_entry
        if entry is None:
            return self.not_screened()
        return Observation(False, f"not included ({entry.final_decision})", _reason(entry))


class Expectation(Protocol):
    """The known correct outcome of a Dummy Study, and how to read it off the run."""

    @property
    def expected(self) -> str: ...

    def observe(self, run: DummyStudyRun) -> Observation:
        """Score what the run left behind."""
        ...


@dataclass(frozen=True)
class ScreenedAs:
    """Screening ends in `decision`. `uncertain` is the study held for a human."""

    decision: EligibilityDecision

    @property
    def expected(self) -> str:
        return self.decision

    def observe(self, run: DummyStudyRun) -> Observation:
        entry = run.ledger_entry
        if entry is None:
            return run.not_screened()
        return Observation(
            entry.final_decision == self.decision, entry.final_decision, _reason(entry)
        )


@dataclass(frozen=True)
class ExcludedByRule:
    """A fixed rule excludes the record before any model sees it."""

    rule: ExclusionRule

    @property
    def expected(self) -> str:
        return f"excluded by rule: {self.rule}"

    def observe(self, run: DummyStudyRun) -> Observation:
        entry = run.ledger_entry
        if entry is None:
            return run.not_screened()
        if entry.rule_exclusion is None:
            return Observation(False, f"{entry.final_decision} by the models", _reason(entry))
        observed = f"excluded by rule: {entry.rule_exclusion.rule}"
        return Observation(entry.rule_exclusion.rule == self.rule, observed, _reason(entry))


@dataclass(frozen=True)
class HeldForHuman:
    """An Escalation with `trigger` is raised on the record (or the Included Study made from
    it), which is held from every Outcome until the Maintainer decides."""

    trigger: EscalationTrigger

    @property
    def expected(self) -> str:
        return f"held: {self.trigger}"

    def observe(self, run: DummyStudyRun) -> Observation:
        study = run.included_study
        subjects = {run.record_id} | (set() if study is None else {study.id})
        raised = [e for e in run.state.escalations if e.subject in subjects and e.is_open]
        held = next((e for e in raised if e.trigger == self.trigger), None)
        if held is not None:
            return Observation(True, f"held: {held.trigger}", held.evidence_seen)
        if raised:
            triggers = ", ".join(e.trigger for e in raised)
            return Observation(False, f"held: {triggers}", raised[0].evidence_seen)
        entry = run.ledger_entry
        if entry is None:
            return run.not_screened()
        return Observation(False, f"not held ({entry.final_decision})", _reason(entry))


Arm = tuple[str, int, int]
"""(Treatment, events, total), as one arm enters the analysis."""


@dataclass(frozen=True)
class AnalysedWithArms:
    """The record is included, and `outcome` is analysed with exactly these arms, after the
    design rules. Arm order doesn't matter."""

    outcome: str
    arms: tuple[Arm, ...]

    @property
    def expected(self) -> str:
        return _arms_text(self.outcome, self.arms)

    def observe(self, run: DummyStudyRun) -> Observation:
        study = run.included_study
        if study is None:
            return run.not_included()
        observed = _outcome_text(study, self.outcome)
        data = study.outcomes.get(self.outcome, ())
        actual = () if isinstance(data, ContrastData) else tuple(_arm(a) for a in data)
        return Observation(
            sorted(actual) == sorted(self.arms), observed, _notes(study, self.outcome)
        )


@dataclass(frozen=True)
class AnalysedWithEstimate:
    """The record is included, and `outcome` is analysed with one reported estimate of
    `treatment` vs `versus`, on the analysis scale (a log odds ratio), with its standard
    error: a crossover trial's paired estimate or a cluster trial's cluster-adjusted one.
    Both match to `tolerance`, the rounding of the source's own numbers."""

    outcome: str
    treatment: str
    versus: str
    estimate: float
    standard_error: float
    tolerance: float = 1e-3

    @property
    def expected(self) -> str:
        return (
            f"{self.outcome}: {self.treatment} vs {self.versus} {self.estimate:.3g} "
            f"(SE {self.standard_error:.3g})"
        )

    def observe(self, run: DummyStudyRun) -> Observation:
        study = run.included_study
        if study is None:
            return run.not_included()
        data = study.outcomes.get(self.outcome)
        observed = _outcome_text(study, self.outcome)
        notes = _notes(study, self.outcome)
        if not isinstance(data, ContrastData) or len(data.contrasts) != 1:
            return Observation(False, observed, notes)
        [contrast] = data.contrasts
        passed = (
            (contrast.treatment, data.baseline.treatment) == (self.treatment, self.versus)
            and abs(contrast.estimate - self.estimate) <= self.tolerance
            and abs(contrast.standard_error - self.standard_error) <= self.tolerance
        )
        return Observation(passed, observed, notes)


@dataclass(frozen=True)
class ListedNotPooled:
    """The record is included, and the published analysis lists it under `outcome` as
    reported but not pooled, for `reason`."""

    outcome: str
    reason: UnpooledReason

    @property
    def expected(self) -> str:
        return f"{self.outcome} listed, not pooled: {self.reason}"

    def observe(self, run: DummyStudyRun) -> Observation:
        study = run.included_study
        if study is None:
            return run.not_included()
        outcome = next((o for o in run.analysis.outcomes if o.outcome.id == self.outcome), None)
        if outcome is None:
            return Observation(False, f"{self.outcome} is not an Outcome", "")
        listed = next((u for u in outcome.unpooled if u.study_id == study.id), None)
        if listed is None:
            return Observation(
                False, _outcome_text(study, self.outcome), _notes(study, self.outcome)
            )
        observed = f"{self.outcome} listed, not pooled: {listed.reason}"
        return Observation(listed.reason == self.reason, observed, listed.detail or "")


@dataclass(frozen=True)
class EntersOnly:
    """The record is included, and enters exactly `outcomes`: no others, not even as
    listed but not pooled."""

    outcomes: frozenset[str]

    @property
    def expected(self) -> str:
        return f"enters only: {', '.join(sorted(self.outcomes))}"

    def observe(self, run: DummyStudyRun) -> Observation:
        study = run.included_study
        if study is None:
            return run.not_included()
        entered = set(study.outcomes) | set(study.reported_without_data)
        observed = f"enters only: {', '.join(sorted(entered)) or 'nothing'}"
        return Observation(entered == self.outcomes, observed, _data_text(study))


@dataclass(frozen=True)
class NewTreatmentFor:
    """The record is included, and a new Treatment is created for it at the network's level
    of detail: its name names both `drug` and `dose`."""

    drug: str
    dose: str

    @property
    def expected(self) -> str:
        return f"new Treatment: {self.drug} {self.dose}"

    def observe(self, run: DummyStudyRun) -> Observation:
        study = run.included_study
        if study is None:
            return run.not_included()
        created = [
            t
            for t in run.state.definition.treatments
            if t.added is not None and t.added.study == study.id
        ]
        if not created:
            return Observation(False, "no new Treatment", _data_text(study))
        names = ", ".join(t.name for t in created)
        passed = any(
            self.drug.casefold() in t.name.casefold() and self.dose.casefold() in t.name.casefold()
            for t in created
        )
        return Observation(passed, f"new Treatment: {names}", _data_text(study))


@dataclass(frozen=True)
class IncludedAs:
    """The record is included as this kind of report: screening accepted it as eligible
    evidence and extraction read its data."""

    report: StudyReport

    @property
    def expected(self) -> str:
        return f"included as {self.report}"

    def observe(self, run: DummyStudyRun) -> Observation:
        study = run.included_study
        if study is None:
            return run.not_included()
        observed = f"included as {study.report}"
        return Observation(study.report == self.report, observed, _data_text(study))


@dataclass(frozen=True)
class Replaces:
    """The record is included, and the Included Study `replaced` (a Registry Result of the
    same trial) is gone from the network, so no participant is counted twice."""

    replaced: str

    @property
    def expected(self) -> str:
        return f"included, replacing {self.replaced}"

    def observe(self, run: DummyStudyRun) -> Observation:
        study = run.included_study
        if study is None:
            return run.not_included()
        if any(s.id == self.replaced for s in run.state.studies):
            return Observation(False, f"included beside {self.replaced}", _data_text(study))
        return Observation(True, f"included, replacing {self.replaced}", _data_text(study))


@dataclass(frozen=True)
class FlaggedConclusionFlip:
    """The record is included in a published version whose Update Note is marked pending a
    human check, with a Conclusion Flip fact that names `about` (such as the Outcome and
    comparison that flipped)."""

    about: str

    @property
    def expected(self) -> str:
        return f"published, marked: Conclusion Flip ({self.about})"

    def observe(self, run: DummyStudyRun) -> Observation:
        study = run.included_study
        if study is None:
            return run.not_included()
        note = run.state.update_notes[-1]
        flips = [f for f in note.facts if f.startswith("Conclusion Flip")]
        detail = " ".join(flips) or " ".join(note.facts)
        if not note.pending_human_check:
            return Observation(False, "published, not marked", detail)
        if not any(self.about in f for f in flips):
            return Observation(False, "published, marked for another Conclusion Flip", detail)
        return Observation(True, self.expected, detail)


@dataclass(frozen=True)
class AllOf:
    """Every one of `expectations` holds."""

    expectations: tuple[Expectation, ...]

    @property
    def expected(self) -> str:
        return "; ".join(e.expected for e in self.expectations)

    def observe(self, run: DummyStudyRun) -> Observation:
        seen = [e.observe(run) for e in self.expectations]
        return Observation(
            all(o.passed for o in seen),
            "; ".join(o.observed for o in seen),
            " ".join(o.detail for o in seen if o.detail and not o.passed),
        )


def _outcome_text(study: IncludedStudy, outcome: str) -> str:
    data = study.outcomes.get(outcome)
    if data is None:
        return f"{outcome} not analysed"
    if isinstance(data, ContrastData):
        return _contrasts_text(outcome, data)
    return _arms_text(outcome, tuple(_arm(a) for a in data))


def _data_text(study: IncludedStudy) -> str:
    """Every Outcome the study is analysed in, with its arms."""
    return "; ".join(_outcome_text(study, o) for o in sorted(study.outcomes))


def _arms_text(outcome: str, arms: tuple[Arm, ...]) -> str:
    return f"{outcome}: " + ", ".join(f"{t} {events}/{total}" for t, events, total in arms)


def _contrasts_text(outcome: str, data: ContrastData) -> str:
    return f"{outcome}: " + ", ".join(
        f"{c.treatment} vs {data.baseline.treatment} {c.estimate:.3g} (SE {c.standard_error:.3g})"
        for c in data.contrasts
    )


def _arm(arm: ArmCount | ArmMean) -> Arm:
    if not isinstance(arm, ArmCount):  # Dummy Studies' Outcomes are binary (#48)
        raise TypeError(f"{arm.treatment}: expected event counts, got a mean")
    return (arm.treatment, arm.events, arm.total)


def _notes(study: IncludedStudy, outcome: str) -> str:
    """What the design rules did to `outcome`, as extraction recorded it."""
    if study.extraction is None:
        return ""
    return study.extraction.notes.get(outcome, "No design rule changed the reported arms.")


def _reason(entry: LedgerEntry) -> str:
    """The reason given by whatever made the final decision."""
    decided_by = entry.eligibility or entry.triage or entry.rule_exclusion
    return "" if decided_by is None else decided_by.reason
