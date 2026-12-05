"""The topical Seed's published pooled estimates: its Summary of findings files (OSF)."""

import re
from collections.abc import Mapping
from pathlib import Path

from meta_project.evidence import EvidenceError, LivingMetaAnalysisDefinition, PublishedEstimate
from meta_project.seed._types import Published
from meta_project.seed._workbook import read_rows

RESULTS = "osf/Meta-analysis results/Meta-analysis results by outcome"

SUMMARY_OF_FINDINGS = {
    "iga-success": "Investigators Global Assessment - binary/primary/SoF_primary_IGA_bin.xlsx",
    "clinician-signs-binary": (
        "clinician reported signs of eczema - binary/primary/SoF_primary_clin_rep_bin.xlsx"
    ),
    "patient-symptoms-binary": (
        "patient reported symptoms of eczema - binary/primary/SoF_primary_pt_rep_bin.xlsx"
    ),
    "application-site-reactions": "local AE site reactions/primary/SoF_primary_local_AE_site.xlsx",
    "pigmentation-changes": (
        "local AE pigmentation events/primary/SoF_primary_local_AE_pigment.xlsx"
    ),
    "skin-thinning": "local AE atrophy events/primary/SoF_primary_local_AE_atrophy.xlsx",
    "withdrawals-adverse-events": "withdrawals due to AEs/primary/SoF_primary_withdrawal.xlsx",
    "clinician-signs-continuous": (
        "clinician reported signs of eczema - continuous/primary/SoF_primary_clin_rep_cont.xlsx"
    ),
    "patient-symptoms-continuous": (
        "patient reported symptoms of eczema - continuous/primary/SoF_primary_pt_rep_cont.xlsx"
    ),
}

_ALIASES = ((" w ", " with "), ("PF 07038124", "PF-07038124"), ("UR 1505", "UR-1505"))
"""The results files abbreviate some node names that the workbooks spell out."""

_NUMBER = r"(-?[\d.]+)"
_ESTIMATE = re.compile(rf"{_NUMBER}\s*\(\s*{_NUMBER}\s*,\s*{_NUMBER}\s*\)")
"""Odds ratios print as "1.55 (1.2, 2.01)"; SMDs as "-.93 (-1.56, -.3)"."""


def published_cochrane_lax_2024(
    folder: Path, definition: LivingMetaAnalysisDefinition
) -> Mapping[str, Published]:
    """Each Outcome's pooled estimates vs the reference, as printed, keyed by Outcome id."""
    by_name = {t.name: t.id for t in definition.treatments}
    published: dict[str, Published] = {}
    for outcome in definition.outcomes:
        path = f"{RESULTS}/{SUMMARY_OF_FINDINGS[outcome.id]}"
        estimates = []
        for row in read_rows(folder / path):
            name = _canonical(row.text("Treatment") or row.text("treatment"))
            effect = row.text("Relative effect (95% CI)") or row.text("relative effect")
            match = _ESTIMATE.fullmatch(effect)
            if not name or match is None:
                continue  # "all evidence" and other summary rows
            if name not in by_name:
                raise EvidenceError(f"{path}: {name!r} is not a Treatment of {definition.id}")
            estimates.append(PublishedEstimate(by_name[name], *_printed(match.groups())))
        published[outcome.id] = Published(path, tuple(estimates))
    return published


def _canonical(name: str) -> str:
    for short, long in _ALIASES:
        name = name.replace(short, long)
    return name


def _printed(values: tuple[str, ...]) -> tuple[str, str, str]:
    """Stata prints ".26"; kept as "0.26", with its precision. A float written out in full
    (".9400000000000001") was printed as two decimals."""
    tidy = tuple(_tidy(v) for v in values)
    return tidy[0], tidy[1], tidy[2]


def _tidy(value: str) -> str:
    if len(value.partition(".")[2]) > 4:
        value = f"{float(value):.2f}"
    sign, digits = ("-", value[1:]) if value.startswith("-") else ("", value)
    return f"{sign}0{digits}" if digits.startswith(".") else value
