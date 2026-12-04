"""What loading a Seed's data produces, for the evidence store and for the Maintainer's check."""

from dataclasses import dataclass

from meta_project.evidence import DataSource, IncludedStudy


@dataclass(frozen=True)
class SetAside:
    """Source data for one Outcome of one study that was not loaded, and why."""

    outcome: str
    study: str
    """The study's label in the Seed."""
    source: DataSource
    reason: str


@dataclass(frozen=True)
class SeedLoad:
    """The Seed's Included Studies, ready for the evidence store, and everything the
    loader set aside. Both go to the Maintainer, who checks them before sign-off."""

    studies: tuple[IncludedStudy, ...]
    set_aside: tuple[SetAside, ...]
