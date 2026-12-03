"""`issues`: the boundary to the issue tracker (ADR-0006, ADR-0007).

Run failures, spending-cap stops and Escalations all reach the Maintainer as GitHub
Issues labelled `ready-for-human`. Tests swap in a fake tracker.
"""

from meta_project.issues._github import GitHubIssues
from meta_project.issues._types import Issue, IssueComment, IssueRef, IssueTracker

__all__ = ["GitHubIssues", "Issue", "IssueComment", "IssueRef", "IssueTracker"]
