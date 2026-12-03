"""`issues`: the issue tracker (GitHub Issues), where the Maintainer hears from the pipeline.

Placeholder for the interface the #20 thread is building; replaced by it on rebase.
"""

from dataclasses import dataclass
from datetime import date
from typing import Protocol


@dataclass(frozen=True)
class Issue:
    title: str
    body: str


@dataclass(frozen=True)
class IssueRef:
    number: int
    url: str


@dataclass(frozen=True)
class IssueComment:
    author: str
    author_association: str
    """GitHub's relation of the author to the repository, such as OWNER or NONE."""
    body: str
    created_on: date
    url: str


class IssueTracker(Protocol):
    def open(self, issue: Issue) -> IssueRef:
        """Open a `ready-for-human` issue."""
        ...

    def comments(self, number: int) -> list[IssueComment]:
        """Every comment on issue `number`, oldest first."""
        ...

    def close(self, number: int, comment: str) -> None:
        """Comment on issue `number`, then close it."""
        ...
