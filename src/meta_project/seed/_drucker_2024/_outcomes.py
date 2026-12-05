"""Where each Outcome of the systemic Living Meta-analysis is in the Seed's workbook.

The Seed (Drucker 2024) names each analysis by a column of its `OutcomeCodes` sheet. A
number in that column puts a scale (an `outcome` of the OUTCOMES sheet) in the analysis,
and the lowest number is the preferred scale when a study reports several.
"""

WORKBOOK = "jama-dermatol-2024-supplement/jamadermatol-e242192-s001.xlsx"
"""Supplement 1 of Drucker et al., JAMA Dermatol 2024, relative to the Seed's folder."""

ANALYSES: dict[str, str] = {
    "iga-success": "iga",
    "easi-50": "easi50",
    "easi-75": "easi75",
    "easi-90": "easi90",
    "serious-adverse-events": "sae",
    "withdrawals-adverse-events": "wdr",
}
"""Outcome id -> the Seed's analysis (`OutcomeCodes` column). Binary Outcomes only so far:
the four continuous ones wait for continuous Outcomes in the Bayesian engine (#31)."""
