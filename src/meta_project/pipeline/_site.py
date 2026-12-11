"""Build the site's data from the evidence store:
evidence -> stats (one fit per Outcome) -> certainty (each comparison's rating) ->
reporting (schema-checked snapshot), plus every published version, frozen as it was
(ADR-0011).
"""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from meta_project import certainty, stats
from meta_project.evidence import (
    Analysis,
    ArmCount,
    ArmMean,
    BayesianAnalysis,
    BayesianPriors,
    ContrastData,
    EvidenceState,
    EvidenceStore,
    FrequentistAnalysis,
    IncludedStudy,
    Outcome,
    OutcomeData,
)
from meta_project.reporting import (
    AnalysedLivingMetaAnalysis,
    OutcomeAnalysis,
    StudyRob,
    UnpooledStudy,
    build_snapshot,
    write_snapshot,
    write_version_snapshot,
)


def build_site_data(evidence_root: Path, out_dir: Path) -> Path:
    """Analyse every Living Meta-analysis on the site and write the current snapshot, and
    publish each version already frozen in the store unchanged."""
    store = EvidenceStore(evidence_root)
    states = _on_site(tuple(store.load(i) for i in store.living_meta_analysis_ids()))
    for state in states:
        lma_id = state.definition.id
        for note in state.update_notes:
            write_version_snapshot(
                store.read_version(lma_id, note.version), lma_id, note.version, out_dir
            )
    return write_snapshot(build_snapshot(tuple(analyse(state) for state in states)), out_dir)


def _on_site(states: Sequence[EvidenceState]) -> tuple[EvidenceState, ...]:
    """Every Living Meta-analysis ready to publish, except that the made-up Skeletons leave
    the site once any real one has its Seed checked: its page is then on the site, or it is
    kept off as a Proof of Concept (GLOSSARY, ADR-0016, ADR-0021)."""
    ready = tuple(state for state in states if state.ready_to_publish)
    if not any(s.definition.purpose == "real" and s.seed_checked for s in states):
        return ready
    return tuple(state for state in ready if state.definition.purpose != "skeleton")


def analyse(state: EvidenceState) -> AnalysedLivingMetaAnalysis:
    definition = state.definition
    return AnalysedLivingMetaAnalysis(
        definition=definition,
        studies=state.studies,
        outcomes=tuple(
            _analyse_outcome(state, outcome, model_for(definition.analysis, outcome))
            for outcome in definition.outcomes
        ),
        screening_ledger=state.screening_ledger,
        update_notes=state.update_notes,
        seed_reproduction=state.seed_reproduction,
        screening_decisions={
            entry.record.id: state.decision_for(entry.record.id) for entry in state.screening_ledger
        },
        escalations=state.escalations,
    )


def model_for(analysis: Analysis, outcome: Outcome) -> stats.ModelSpec:
    """The Seed's statistical framework (ADR-0002) as a `stats` model specification for
    one Outcome, with the Seed's own priors for its kind where it set any."""
    match analysis:
        case BayesianAnalysis(effects=effects, random_seed=random_seed, priors=priors):
            return stats.BayesianModel(
                effects=effects,
                random_seed=random_seed,
                priors=_engine_priors(priors.get(outcome.kind)),
            )
        case FrequentistAnalysis(effects=effects, style=style):
            return stats.FrequentistModel(effects=effects, style=style)


def _engine_priors(priors: BayesianPriors | None) -> stats.BayesianPriors:
    if priors is None:
        return stats.BayesianPriors()
    heterogeneity = priors.heterogeneity
    return stats.BayesianPriors(
        om_scale=priors.om_scale,
        heterogeneity=stats.UniformSD()
        if heterogeneity is None
        else stats.LogNormalVariance(heterogeneity.meanlog, heterogeneity.sdlog),
    )


def _analyse_outcome(
    state: EvidenceState, outcome: Outcome, model: stats.ModelSpec
) -> OutcomeAnalysis:
    """Fit one Outcome's network. A study enters only the Outcomes it has data for, and not
    while an Escalation holds it or after the Maintainer excluded it (#17). Studies that
    report the Outcome but add nothing to its estimates are listed with the reason (#15),
    and so are trials of an age group it doesn't analyse (#121)."""
    pooled = state.pooled_studies(outcome.id)
    network = _network(state.definition.reference_treatment, outcome, pooled)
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
        certainty=() if fit is None else _rate_certainty(network, fit, model, outcome, pooled),
        risk_of_bias=tuple(
            StudyRob(
                study.id,
                study.risk_of_bias(outcome.id),
                None if study.extraction is None else study.extraction.pipeline_version,
            )
            for study in pooled
        ),
        unpooled=(
            *(UnpooledStudy(n.study_id, n.reason) for n in engine_not_pooled),
            *(
                UnpooledStudy(study.id, without.reason, without.detail)
                for study, without in state.reported_without_data(outcome.id)
            ),
            *(
                _left_out(state, study)
                for study in state.studies_reporting(outcome.id)
                if study not in pooled
            ),
        ),
    )


def _left_out(state: EvidenceState, study: IncludedStudy) -> UnpooledStudy:
    """Why a study that reports an Outcome is not in its network: an Escalation holds it,
    the Maintainer excluded it, or it is a trial of an age group not analysed here."""
    if state.is_held(study.id):
        return UnpooledStudy(study.id, "held-for-maintainer")
    if state.human_decision(study.id) == "exclude":
        return UnpooledStudy(study.id, "excluded-by-maintainer")
    ages = "" if study.ages is None else f" ({study.ages})"
    return UnpooledStudy(
        study.id,
        "other-age-group",
        f"A trial in {study.age_group}{ages}; this network analyses "
        f"{state.definition.analysed_age_group}.",
    )


def _rate_certainty(
    network: stats.Network,
    fit: stats.NetworkFit,
    model: stats.ModelSpec,
    outcome: Outcome,
    studies: Sequence[IncludedStudy],
) -> tuple[certainty.ComparisonCertainty, ...]:
    """Rate every comparison of the fit from the studies it pooled and their RoB (ADR-0012).

    The rules' thresholds are set on the odds ratio scale, so a continuous Outcome is not
    rated until it has thresholds of its own (#51)."""
    if not isinstance(network, stats.BinaryNetwork):
        return ()
    left_out = {n.study_id for n in fit.not_pooled}
    fitted = replace(
        network, studies=tuple(s for s in network.studies if s.study_id not in left_out)
    )
    return certainty.rate_certainty(
        fit,
        stats.comparison_evidence(fitted, model.effects),
        {
            s.id: judgement.overall
            for s in studies
            if (judgement := s.risk_of_bias(outcome.id)) is not None
        },
    )


def _network(reference: str, outcome: Outcome, studies: Sequence[IncludedStudy]) -> stats.Network:
    """The Outcome's data as `stats` takes it, on the Outcome's effect measure."""
    match outcome.effect_measure:
        case "OR":
            return stats.BinaryNetwork(
                reference=reference,
                better=outcome.better,
                studies=tuple(_binary_study(s.id, s.outcomes[outcome.id]) for s in studies),
            )
        case "MD" | "SMD" as measure:
            return stats.ContinuousNetwork(
                reference=reference,
                better=outcome.better,
                measure=measure,
                studies=tuple(_continuous_study(s.id, s.outcomes[outcome.id]) for s in studies),
            )


# `evidence` checks every arm against its Outcome's kind, so these never meet the other kind.


def _binary_study(study_id: str, data: OutcomeData) -> stats.BinaryStudy | stats.ContrastStudy:
    if isinstance(data, ContrastData):
        return _contrast_study(study_id, data)
    out = []
    for arm in data:
        assert isinstance(arm, ArmCount)
        out.append(stats.BinaryArm(arm.treatment, arm.events, arm.total))
    return stats.BinaryStudy(study_id, tuple(out))


def _continuous_study(
    study_id: str, data: OutcomeData
) -> stats.ContinuousStudy | stats.ContrastStudy:
    if isinstance(data, ContrastData):
        return _contrast_study(study_id, data)
    out = []
    for arm in data:
        assert isinstance(arm, ArmMean)
        out.append(stats.ContinuousArm(arm.treatment, arm.mean, arm.sd, arm.total))
    return stats.ContinuousStudy(study_id, tuple(out))


def _contrast_study(study_id: str, data: ContrastData) -> stats.ContrastStudy:
    return stats.ContrastStudy(
        study_id=study_id,
        baseline=data.baseline.treatment,
        contrasts=tuple(
            stats.ArmContrast(c.treatment, c.estimate, c.standard_error, c.total)
            for c in data.contrasts
        ),
        baseline_standard_error=data.baseline.standard_error,
        baseline_total=data.baseline.total,
    )
