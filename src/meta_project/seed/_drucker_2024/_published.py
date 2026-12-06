"""The systemic Seed's published results: the league tables of its Supplement 2.

eTables 9-12 of Supplement 2 give the main binary analyses for the ten doses approved for
clinical practice: odds ratios (95% credible intervals) for every pair, and each dose's
SUCRA, computed over the whole network. Only the Placebo row is kept here, read as each
dose against placebo; the other cells follow from it in the Seed's own model.

The Seed published no results for serious adverse events or withdrawals due to adverse
events: the article presents only the efficacy Outcomes of the approved doses, and says
"results for complete networks and other outcomes are available from the authors on
request".

The PDF's tables are transcribed below, since nothing in the project reads PDFs as data.
The Seed's R prints `round(x, 1)`, which drops a trailing zero ("4", "14"); those zeros are
restored ("4.0", "14.0") so that each number carries the precision it was printed to. The
transcription was checked against an independent run of the Seed's own `gemtc` code on the
loaded data: every number agreed to the printed digit (#10).
"""

from collections.abc import Mapping
from pathlib import Path

from meta_project.evidence import EvidenceError, LivingMetaAnalysisDefinition, PublishedEstimate
from meta_project.seed._types import NotPublished, Published

SUPPLEMENT = "jama-dermatol-2024-supplement/jamadermatol-e242192-s002.pdf"
ARTICLE = "https://doi.org/10.1001/jamadermatol.2024.2192"

NOT_PUBLISHED = (
    "The Seed published no results for this Outcome. Its article (Methods) says: results "
    "for complete networks and other outcomes are available from the authors on request."
)

_COLUMNS = (
    "abrocitinib-100mg-od",
    "abrocitinib-200mg-od",
    "baricitinib-2mg-od",
    "baricitinib-4mg-od",
    "dupilumab-600mg-300mg-q2w",
    "lebrikizumab-500mg-250mg-q2w",
    "placebo",
    "tralokinumab-600mg-300mg-q2w",
    "upadacitinib-15mg-od",
    "upadacitinib-30mg-od",
)
"""The ten approved doses, in the tables' column order."""

_REFERENCE = "placebo"

_NOT_PUBLISHED_OUTCOMES = ("serious-adverse-events", "withdrawals-adverse-events")

_TABLES: Mapping[str, tuple[str, str, str]] = {
    "easi-50": (
        "eTable 9",
        "4.6 3.4 6.1 | 10.1 7.4 14.0 | 2.6 2.0 3.3 | 3.1 2.3 4.0 | 6.5 5.3 7.9 | 4.5 3.4 6.0 | "
        "2.7 2.2 3.5 | 11.3 6.3 20.8 | 16.6 8.9 32.5",
        "0.79 0.95 0.58 0.66 0.89 0.79 0.15 0.61 0.95 0.98",
    ),
    "easi-75": (
        "eTable 10",
        "4.6 3.4 6.4 | 9.8 7.4 13.3 | 2.6 2.0 3.5 | 3.0 2.2 4.2 | 6.2 5.0 7.5 | 4.5 3.5 6.0 | "
        "2.3 1.8 2.9 | 7.7 5.9 10.0 | 12.9 10.2 16.6",
        "0.74 0.93 0.53 0.59 0.83 0.73 0.14 0.47 0.89 0.97",
    ),
    "easi-90": (
        "eTable 11",
        "5.6 3.9 7.9 | 10.6 7.8 14.3 | 2.5 1.7 3.5 | 3.3 2.3 4.8 | 6.2 5.0 7.7 | 4.1 3.0 5.5 | "
        "2.3 1.7 3.0 | 8.5 6.5 11.2 | 16.1 12.6 20.6",
        "0.67 0.87 0.35 0.47 0.72 0.55 0.09 0.32 0.82 0.93",
    ),
    "iga-success": (
        "eTable 12",
        "4.4 3.2 6.0 | 8.4 6.3 11.2 | 2.4 1.8 3.3 | 3.1 2.2 4.4 | 5.3 4.2 6.6 | 4.0 3.0 5.3 | "
        "2.0 1.6 2.5 | 8.4 6.4 11.1 | 15.3 11.6 20.3",
        "0.72 0.89 0.50 0.61 0.79 0.69 0.17 0.42 0.89 0.96",
    ),
}
"""Outcome -> its table, then its Placebo row's odds ratios (estimate, lower, upper for
each column but placebo's own) and its SUCRA row, in the tables' column order."""


def published_drucker_2024(
    folder: Path, definition: LivingMetaAnalysisDefinition
) -> Mapping[str, Published | NotPublished]:
    """Every Outcome of `definition`, with what the Seed published for it. `folder` is
    not read: the tables are transcribed above."""
    result: dict[str, Published | NotPublished] = {}
    for outcome in definition.outcomes:
        if outcome.id in _NOT_PUBLISHED_OUTCOMES:
            result[outcome.id] = NotPublished(ARTICLE, NOT_PUBLISHED)
        elif outcome.id in _TABLES:
            result[outcome.id] = _table(*_TABLES[outcome.id])
        else:
            raise EvidenceError(f"{definition.id}: no published results known for {outcome.id}")
    return result


def _table(name: str, placebo_row: str, sucra_row: str) -> Published:
    doses = [c for c in _COLUMNS if c != _REFERENCE]
    cells = [cell.split() for cell in placebo_row.split("|")]
    return Published(
        f"{SUPPLEMENT} ({name})",
        tuple(PublishedEstimate(dose, *cell) for dose, cell in zip(doses, cells, strict=True)),
        sucra=dict(zip(_COLUMNS, sucra_row.split(), strict=True)),
    )
