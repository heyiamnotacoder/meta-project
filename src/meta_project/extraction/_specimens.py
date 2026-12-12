"""The specimen inputs an extraction Prompt Set's fingerprint is taken on (ADR-0023).

Changing them changes every set's fingerprint and fails the lock test: change them only
with a deliberate re-lock, in the same pull request, saying why."""

from datetime import date

from meta_project.evidence import (
    FrequentistAnalysis,
    LivingMetaAnalysisDefinition,
    Outcome,
    ScreenedRecord,
    Treatment,
)
from meta_project.retrieval import SourceText

_TREATMENTS = (Treatment("placebo", "Placebo"), Treatment("drug-10", "Drug 10 mg"))
_BINARY = Outcome("response", "Specimen response", "binary", "OR", "higher")
SPECIMEN_DEFINITIONS = (
    LivingMetaAnalysisDefinition(
        id="specimen-binary",
        title="Specimen binary network",
        condition="Specimen condition",
        analysis=FrequentistAnalysis(effects="random"),
        reference_treatment="placebo",
        treatments=_TREATMENTS,
        outcomes=(_BINARY,),
        eligibility_rule="Randomised controlled trials of any drug for the specimen condition.",
        extraction_rule="Time point: the visit closest to week 12 at which the trial reports it.",
    ),
    LivingMetaAnalysisDefinition(
        id="specimen-mixed",
        title="Specimen mixed network",
        condition="Specimen condition",
        analysis=FrequentistAnalysis(effects="random"),
        reference_treatment="placebo",
        treatments=_TREATMENTS,
        outcomes=(
            _BINARY,
            Outcome("itch", "Specimen itch score", "continuous", "MD", "lower"),
            Outcome("severity", "Specimen severity", "continuous", "SMD", "lower"),
        ),
    ),
)
"""Fixed definitions that between them show every part of an extraction request: a
network with binary Outcomes only, with an eligibility rule and an extraction rule, and one
with binary, MD and SMD Outcomes and neither. Sets before extraction-11 read no extraction
rule, so adding it left their fingerprints as they were."""
SPECIMEN_RECORD = ScreenedRecord(
    id="pubmed:1",
    source="pubmed",
    title="A specimen trial",
    entry_date=date(2026, 1, 1),
    pmid="1",
    doi="10.0000/specimen",
    registry_ids=("NCT00000001",),
)
SPECIMEN_SOURCE = SourceText(kind="pmc_xml", ref="PMC1", text="The specimen trial's full text.")
