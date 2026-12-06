"""The systemic Seed's published results: the league tables of its Supplement 2.

eTables 1, 3, 5, 7 and 9-12 of Supplement 2 give the main analyses for the doses approved
for clinical practice (ten, or eight for DLQI, where no upadacitinib trial reports it):
mean differences in change from baseline or odds ratios (95% credible intervals) for every
pair, and each dose's SUCRA, computed over the whole network. Only the Placebo row is kept
here, read as each dose against placebo; the other cells follow from it in the Seed's own
model. In the continuous tables a negative number in the Placebo row is a larger fall in
the score on the dose than on placebo, which is our mean difference (dose - placebo).

The Seed published no results for serious adverse events or withdrawals due to adverse
events: the article presents only the efficacy Outcomes of the approved doses, and says
"results for complete networks and other outcomes are available from the authors on
request".

The PDF's tables are transcribed below, since nothing in the project reads PDFs as data.
The Seed's R prints `round(x, 1)`, which drops a trailing zero ("4", "-11"); those zeros
are restored ("4.0", "-11.0") so that each number carries the precision it was printed to.
Each Placebo row was checked against the table's Placebo column, its mirror image. The
binary transcription was also checked against an independent run of the Seed's own
`gemtc` code on the loaded data: every number agreed to the printed digit (#10).
"""

from collections.abc import Mapping
from dataclasses import dataclass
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

_NO_UPADACITINIB = tuple(c for c in _COLUMNS if not c.startswith("upadacitinib"))
"""eTable 5 (DLQI): no upadacitinib trial in the network reports it."""

_REFERENCE = "placebo"

_NOT_PUBLISHED_OUTCOMES = ("serious-adverse-events", "withdrawals-adverse-events")


@dataclass(frozen=True)
class _Table:
    name: str
    placebo_row: str
    """Estimate, lower and upper bound for each column but placebo's own, `|` between."""
    sucra_row: str
    columns: tuple[str, ...] = _COLUMNS


_TABLES: Mapping[str, _Table] = {
    "easi": _Table(
        "eTable 1",
        "-8.5 -10.3 -6.7 | -12.8 -14.6 -11.1 | -5.1 -6.9 -3.4 | -7.5 -9.4 -5.6 | "
        "-10.5 -11.9 -9.2 | -8.5 -10.4 -6.5 | -6.2 -7.8 -4.7 | -11.0 -12.6 -9.4 | "
        "-13.5 -15.2 -11.9",
        "0.75 0.92 0.51 0.69 0.85 0.75 0.12 0.60 0.87 0.94",
    ),
    "poem": _Table(
        "eTable 3",
        "-5.1 -6.1 -4.1 | -8.4 -9.3 -7.5 | -3.8 -4.9 -2.7 | -5.4 -6.6 -4.2 | "
        "-7.3 -8.0 -6.7 | -6.2 -7.4 -5.1 | -4.2 -5.0 -3.4 | -7.0 -11.2 -2.9 | "
        "-10.7 -14.8 -6.5",
        "0.65 0.32 0.52 0.69 0.84 0.76 0.17 0.56 0.79 0.97",
    ),
    "dlqi": _Table(
        "eTable 5",
        "-3.4 -4.3 -2.6 | -5.6 -6.3 -4.8 | -2.3 -3.1 -1.4 | -3.5 -4.4 -2.6 | "
        "-4.9 -5.4 -4.3 | -4.7 -6.4 -2.8 | -2.4 -3.1 -1.6",
        "0.73 0.94 0.57 0.74 0.87 0.85 0.22 0.58",
        _NO_UPADACITINIB,
    ),
    "pp-nrs": _Table(
        "eTable 7",
        "-1.6 -2.1 -1.1 | -2.4 -3.0 -1.8 | -1.2 -1.6 -0.9 | -1.6 -2.0 -1.3 | "
        "-2.1 -2.3 -1.8 | -2.1 -2.6 -1.7 | -1.0 -1.2 -0.7 | -2.4 -2.8 -2.0 | "
        "-3.3 -3.6 -3.1",
        "0.56 0.84 0.44 0.58 0.72 0.75 0.09 0.35 0.84 0.99",
    ),
    "easi-50": _Table(
        "eTable 9",
        "4.6 3.4 6.1 | 10.1 7.4 14.0 | 2.6 2.0 3.3 | 3.1 2.3 4.0 | 6.5 5.3 7.9 | 4.5 3.4 6.0 | "
        "2.7 2.2 3.5 | 11.3 6.3 20.8 | 16.6 8.9 32.5",
        "0.79 0.95 0.58 0.66 0.89 0.79 0.15 0.61 0.95 0.98",
    ),
    "easi-75": _Table(
        "eTable 10",
        "4.6 3.4 6.4 | 9.8 7.4 13.3 | 2.6 2.0 3.5 | 3.0 2.2 4.2 | 6.2 5.0 7.5 | 4.5 3.5 6.0 | "
        "2.3 1.8 2.9 | 7.7 5.9 10.0 | 12.9 10.2 16.6",
        "0.74 0.93 0.53 0.59 0.83 0.73 0.14 0.47 0.89 0.97",
    ),
    "easi-90": _Table(
        "eTable 11",
        "5.6 3.9 7.9 | 10.6 7.8 14.3 | 2.5 1.7 3.5 | 3.3 2.3 4.8 | 6.2 5.0 7.7 | 4.1 3.0 5.5 | "
        "2.3 1.7 3.0 | 8.5 6.5 11.2 | 16.1 12.6 20.6",
        "0.67 0.87 0.35 0.47 0.72 0.55 0.09 0.32 0.82 0.93",
    ),
    "iga-success": _Table(
        "eTable 12",
        "4.4 3.2 6.0 | 8.4 6.3 11.2 | 2.4 1.8 3.3 | 3.1 2.2 4.4 | 5.3 4.2 6.6 | 4.0 3.0 5.3 | "
        "2.0 1.6 2.5 | 8.4 6.4 11.1 | 15.3 11.6 20.3",
        "0.72 0.89 0.50 0.61 0.79 0.69 0.17 0.42 0.89 0.96",
    ),
}
"""Outcome -> its table in Supplement 2."""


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
            result[outcome.id] = _published(_TABLES[outcome.id])
        else:
            raise EvidenceError(f"{definition.id}: no published results known for {outcome.id}")
    return result


def _published(table: _Table) -> Published:
    doses = [c for c in table.columns if c != _REFERENCE]
    cells = [cell.split() for cell in table.placebo_row.split("|")]
    return Published(
        f"{SUPPLEMENT} ({table.name})",
        tuple(PublishedEstimate(dose, *cell) for dose, cell in zip(doses, cells, strict=True)),
        sucra=dict(zip(table.columns, table.sucra_row.split(), strict=True)),
    )
