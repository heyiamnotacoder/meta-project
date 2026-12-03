"""The issue tracker interface."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Issue:
    title: str
    """Also its identity: an open issue with the same title is the same issue."""
    body: str
    """Markdown."""


@dataclass(frozen=True)
class IssueRef:
    number: int
    url: str


class IssueTracker(Protocol):
    def open(self, issue: Issue) -> IssueRef:
        """Raise `issue` for a human. If one with the same title is still open, add the
        body to it as a comment instead, and return that one."""
        ...
