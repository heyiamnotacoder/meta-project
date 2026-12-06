"""What loading a Seed's data produces, for the evidence store and for the Maintainer's check."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field

from meta_project.evidence import DataSource, IncludedStudy, NoDataReason, PublishedEstimate


@dataclass(frozen=True)
class SetAside:
    """Source data for one Outcome of one study that was not loaded as arm counts, and why."""

    outcome: str
    study_label: str
    """The study as the Seed names it."""
    source: DataSource
    reason: str
    recorded_as: NoDataReason | None = None
    """Set when the study file records the Outcome as reported without data, for the page
    to list. None when the study adds nothing to this Outcome's network (all its arms
    but one are on drugs outside it), as in the Seed's own analysis."""


@dataclass(frozen=True)
class Published:
    """One Outcome's pooled estimates as the Seed published them."""

    source: str
    """The results file, relative to the Seed's folder in `seed-sources/`."""
    estimates: tuple[PublishedEstimate, ...]
    sucra: Mapping[str, str] = field(default_factory=dict)
    """Treatment -> its SUCRA as printed, where the Seed published rankings."""


@dataclass(frozen=True)
class NotPublished:
    """An Outcome the Seed analysed but published no results for."""

    source: str
    """Where the Seed says so: its article's URL."""
    statement: str
    """What it says instead, for the page."""


@dataclass(frozen=True)
class SeedLoad:
    """The Seed's Included Studies, ready for the evidence store, and everything the
    loader set aside. Both go to the Maintainer, who checks them before sign-off."""

    studies: tuple[IncludedStudy, ...]
    set_aside: tuple[SetAside, ...]

    def report(self) -> str:
        """What the load did not use, by Outcome, as Markdown for the Maintainer's check."""
        by_outcome: defaultdict[str, list[SetAside]] = defaultdict(list)
        for item in self.set_aside:
            by_outcome[item.outcome].append(item)
        lines = [
            f"# Seed data set aside\n\n{len(self.studies)} studies loaded; "
            f"{len(self.set_aside)} study Outcomes set aside.\n"
        ]
        for outcome, items in sorted(by_outcome.items()):
            lines.append(f"\n## {outcome}\n")
            lines.extend(
                f"- **{i.study_label}** (rows {', '.join(map(str, i.source.rows))}): {i.reason}"
                + (f" Recorded as {i.recorded_as}." if i.recorded_as else "")
                for i in items
            )
        return "\n".join(lines) + "\n"
