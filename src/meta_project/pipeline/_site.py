"""Build the site's data from the evidence store:
evidence -> stats (one fit per Outcome) -> reporting (schema-checked snapshot).
"""

from collections.abc import Sequence
from pathlib import Path

from meta_project import stats
from meta_project.evidence import EvidenceState, EvidenceStore, IncludedStudy, Outcome
from meta_project.reporting import (
    AnalysedLivingMetaAnalysis,
    OutcomeAnalysis,
    build_snapshot,
    write_snapshot,
)


def build_site_data(evidence_root: Path, out_dir: Path) -> Path:
    """Analyse every Living Meta-analysis in the store and write the site snapshot."""
    store = EvidenceStore(evidence_root)
    analyses = tuple(analyse(store.load(i)) for i in store.living_meta_analysis_ids())
    return write_snapshot(build_snapshot(analyses), out_dir)


def analyse(state: EvidenceState) -> AnalysedLivingMetaAnalysis:
    definition = state.definition
    model = stats.FrequentistModel(effects=definition.effects)
    outcomes = []
    for outcome in definition.outcomes:
        studies = state.pooled_studies(outcome.id)
        network = _network(definition.reference_treatment, outcome, studies)
        outcomes.append(OutcomeAnalysis(outcome, network, stats.fit(network, model)))
    return AnalysedLivingMetaAnalysis(
        definition=definition,
        outcomes=tuple(outcomes),
        screening_ledger=state.screening_ledger,
        screening_decisions={
            entry.record.id: state.decision_for(entry.record.id) for entry in state.screening_ledger
        },
    )


def _network(
    reference: str, outcome: Outcome, studies: Sequence[IncludedStudy]
) -> stats.BinaryNetwork:
    return stats.BinaryNetwork(
        reference=reference,
        better=outcome.better,
        studies=tuple(
            stats.BinaryStudy(
                study_id=study.id,
                arms=tuple(
                    stats.BinaryArm(arm.treatment, arm.events, arm.total)
                    for arm in study.outcomes[outcome.id]
                ),
            )
            for study in studies
        ),
    )
