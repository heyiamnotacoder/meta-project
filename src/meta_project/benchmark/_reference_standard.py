"""What screening is scored against: a reference standard's studies, each with a decision
and every identifier its records are known by (ADR-0008, ADR-0027).

A back-test's Seed (`BackTestSet`) and a Tuning Run's Reference Set (`ReferenceSet`) are
both reference standards, so one scoring serves both.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal, Protocol

from meta_project.benchmark._identifiers import identifier_keys

ReferenceDecision = Literal["include", "exclude"]


@dataclass(frozen=True)
class ReferenceStudy:
    label: str | None
    """The study's name in reports. Every included study has one; an excluded record that
    reports no trial (a review, say) may not."""
    decision: ReferenceDecision
    reason: str | None
    """The reference's reason for an exclusion; None for an included study."""
    identifiers: frozenset[str]
    """Keys a screened record is matched on (`record_keys`): any one matching makes the
    record one of this study's."""


class ReferenceStandard(Protocol):
    @property
    def reference_studies(self) -> tuple[ReferenceStudy, ...]: ...


def ledger_key(record_id: str) -> str:
    """The match key of a record by its Screening Ledger key, for a reference standard that
    judged the very records screened (a Reference Set judges a Record Snapshot's)."""
    return f"record:{record_id}"


def record_keys(
    record_id: str, pmid: str | None, doi: str | None, registry_ids: Iterable[str]
) -> list[str]:
    """Every key a screened record can be matched on: its ledger key and its identifiers."""
    return [
        ledger_key(record_id),
        *identifier_keys([pmid] if pmid else [], [doi] if doi else [], registry_ids),
    ]
