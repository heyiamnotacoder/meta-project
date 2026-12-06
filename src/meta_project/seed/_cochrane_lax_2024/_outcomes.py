"""Where each Outcome of the topical Living Meta-analysis is in the Seed's workbooks.

The Seed (Lax 2024) has nine short-term NMAs: seven binary (odds ratios) and two
continuous (standardised mean differences).
"""

from dataclasses import dataclass

from meta_project.seed._cochrane_lax_2024._blocks import Block

WORKBOOKS = "osf/Data extraction files/Included studies data summarised by outcome"
CHARACTERISTICS = f"{WORKBOOKS}/20230724_Characteristics.xlsx"


@dataclass(frozen=True)
class _Workbook:
    workbook: str
    """File name in `WORKBOOKS`."""

    @property
    def path(self) -> str:
        return f"{WORKBOOKS}/{self.workbook}"


@dataclass(frozen=True)
class OutcomeSource(_Workbook):
    """A binary Outcome: the arms' counts."""

    count: str
    """The count columns are "Intervention <count>" and "Comparator <count>"."""
    adverse_events: frozenset[str] | None = None
    """For the Local AE workbook: the "Adverse event" labels that belong to this Outcome."""

    def wants(self, block: Block) -> bool:
        """Short-term rows, and for adverse events only this Outcome's."""
        if block.timepoint != "short-term":
            return False
        if self.adverse_events is None:
            return True
        return block.head.text("Adverse event").lower() in self.adverse_events


@dataclass(frozen=True)
class MeanSource(_Workbook):
    """A continuous Outcome: the arms' means and their dispersion."""

    instruments: tuple[str, ...]
    """The Seed's instruments for this Outcome, most preferred first, as the start of the
    workbook's "Instrument" text (Lax 2024, Types of outcome measures). Any other
    instrument comes last."""

    def wants(self, block: Block) -> bool:
        """Every row: the baseline rows turn changes into end scores (M4)."""
        return True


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

OUTCOMES: dict[str, OutcomeSource | MeanSource] = {
    "iga-success": OutcomeSource("20230724_IGA_bin.xlsx", "successes"),
    "clinician-signs-binary": OutcomeSource("20230724_Clinician_signs_bin.xlsx", "successes"),
    "patient-symptoms-binary": OutcomeSource("20230724_Patient_symptoms_bin.xlsx", "successes"),
    "application-site-reactions": OutcomeSource("20230724_Local AE.xlsx", "events", SITE_REACTIONS),
    "pigmentation-changes": OutcomeSource("20230724_Local AE.xlsx", "events", PIGMENTATION),
    "skin-thinning": OutcomeSource("20230724_Local AE.xlsx", "events", SKIN_THINNING),
    "withdrawals-adverse-events": OutcomeSource("20230724_Withdrawals.xlsx", "withdrawals"),
    "clinician-signs-continuous": MeanSource(
        "20230724_Clinician_signs_cont.xlsx", ("EASI", "SCORAD", "SASSAD", "BSA")
    ),
    "patient-symptoms-continuous": MeanSource(
        "20230724_Patient_symptoms_cont.xlsx",
        ("POEM", "PP-NRS", "PO-SCORAD", "Itch", "SA-EASI", "PGA", "ADAM"),
    ),
}
