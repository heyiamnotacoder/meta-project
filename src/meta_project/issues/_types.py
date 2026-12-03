"""The issue tracker interface."""

from dataclasses import dataclass
from datetime import date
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


@dataclass(frozen=True)
class IssueComment:
    author: str
    author_association: str
    """The author's relation to the repository, as GitHub gives it: OWNER, MEMBER,
    COLLABORATOR, or something else for people without a role (NONE, CONTRIBUTOR...)."""
    body: str
    created_on: date
    url: str


class IssueTracker(Protocol):
    def open(self, issue: Issue) -> IssueRef:
        """Raise `issue` for a human. If one with the same title is still open, add the
        body to it as a comment instead, and return that one."""
        ...

    def comments(self, number: int) -> list[IssueComment]:
        """Every comment on issue `number`, oldest first."""
        ...

    def close(self, number: int, comment: str) -> None:
        """Add `comment` to issue `number`, then close it."""
        ...
