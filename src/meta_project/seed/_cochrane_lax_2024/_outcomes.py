"""Where each Outcome of the topical Living Meta-analysis is in the Seed's workbooks.

The Seed (Lax 2024) has nine short-term NMAs. The seven binary ones are loaded here; the
two continuous ones (SMD) wait for continuous Outcomes in the evidence store (#31).
"""

from dataclasses import dataclass

WORKBOOKS = "osf/Data extraction files/Included studies data summarised by outcome"
CHARACTERISTICS = f"{WORKBOOKS}/20230724_Characteristics.xlsx"


@dataclass(frozen=True)
class OutcomeSource:
    workbook: str
    """File name in `WORKBOOKS`."""
    count: str
    """The count columns are "Intervention <count>" and "Comparator <count>"."""
    adverse_events: frozenset[str] | None = None
    """For the Local AE workbook: the "Adverse event" labels that belong to this Outcome."""

    @property
    def path(self) -> str:
        return f"{WORKBOOKS}/{self.workbook}"


SITE_REACTIONS = frozenset(
    {
        "application site irritation",
        "application site pain",
        "application site reactions",
        "burning",
        "burning or stinging",
        "burning/stinging",
        "irritation",
        "local adverse reaction",
        "reaction not otherwise specified",
        "sensitivity",
        "skin irritation",
        "stinging",
        "stinging and burning",
        "tingling",
        "tolerability events",
        "warmth, stinging, burning",
    }
)
PIGMENTATION = frozenset(
    {"hyperpigmentation", "hypopigmentation", "pigmentation changes", "skin colour change"}
)
SKIN_THINNING = frozenset(
    {
        "facial telangiectasia",
        "sign of skin thinning: striae",
        "sign of skin thinning: telangiectasia",
        "skin atrophy",
        "skin thinning",
    }
)

OUTCOMES: dict[str, OutcomeSource] = {
    "iga-success": OutcomeSource("20230724_IGA_bin.xlsx", "successes"),
    "clinician-signs-binary": OutcomeSource("20230724_Clinician_signs_bin.xlsx", "successes"),
    "patient-symptoms-binary": OutcomeSource("20230724_Patient_symptoms_bin.xlsx", "successes"),
    "application-site-reactions": OutcomeSource("20230724_Local AE.xlsx", "events", SITE_REACTIONS),
    "pigmentation-changes": OutcomeSource("20230724_Local AE.xlsx", "events", PIGMENTATION),
    "skin-thinning": OutcomeSource("20230724_Local AE.xlsx", "events", SKIN_THINNING),
    "withdrawals-adverse-events": OutcomeSource("20230724_Withdrawals.xlsx", "withdrawals"),
}
