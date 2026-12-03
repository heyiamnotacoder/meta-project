"""Build the site's data from the evidence store:
evidence -> stats (one fit per Outcome) -> reporting (schema-checked snapshot),
plus every published version, frozen as it was (ADR-0007).
"""

from collections.abc import Sequence
from pathlib import Path

from meta_project import stats
from meta_project.evidence import EvidenceState, EvidenceStore, IncludedStudy, Outcome
from meta_project.reporting import (
    AnalysedLivingMetaAnalysis,
    OutcomeAnalysis,
    UnpooledStudy,
    build_snapshot,
    write_snapshot,
    write_version_snapshot,
)


def build_site_data(evidence_root: Path, out_dir: Path) -> Path:
    """Analyse every Living Meta-analysis in the store and write the current snapshot, and
    publish each version already frozen in the store unchanged."""
    store = EvidenceStore(evidence_root)
    states = tuple(store.load(i) for i in store.living_meta_analysis_ids())
    for state in states:
        lma_id = state.definition.id
        for note in state.update_notes:
            write_version_snapshot(
                store.read_version(lma_id, note.version), lma_id, note.version, out_dir
            )
    return write_snapshot(build_snapshot(tuple(analyse(state) for state in states)), out_dir)


def analyse(state: EvidenceState) -> AnalysedLivingMetaAnalysis:
    definition = state.definition
    model = stats.FrequentistModel(effects=definition.effects)
    return AnalysedLivingMetaAnalysis(
        definition=definition,
        studies=state.studies,
        outcomes=tuple(_analyse_outcome(state, outcome, model) for outcome in definition.outcomes),
        screening_ledger=state.screening_ledger,
        update_notes=state.update_notes,
    )


def _analyse_outcome(
    state: EvidenceState, outcome: Outcome, model: stats.ModelSpec
) -> OutcomeAnalysis:
    """Fit one Outcome's network. A study enters only the Outcomes it has data for. Studies
    that report the Outcome but add nothing to its estimates are listed with the reason (#15)."""
    network = _network(
        state.definition.reference_treatment, outcome, state.studies_reporting(outcome.id)
    )
    fit: stats.NetworkFit | None
    try:
        fit = stats.fit(network, model)
        engine_not_pooled = fit.not_pooled
    except stats.NoConnectedEvidenceError as nothing_to_pool:
        # Shown without estimates until a trial links it to the reference (story 50).
        fit, engine_not_pooled = None, nothing_to_pool.not_pooled
    return OutcomeAnalysis(
        outcome,
        network,
        fit,
        unpooled=(
            *(UnpooledStudy(n.study_id, n.reason) for n in engine_not_pooled),
            *(
                UnpooledStudy(study.id, without.reason, without.detail)
                for study, without in state.reported_without_data(outcome.id)
            ),
        ),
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
