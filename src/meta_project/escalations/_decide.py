"""Reading the Maintainer's decision from the Escalation's issue."""

from collections.abc import Sequence
from datetime import date

from meta_project.evidence import Escalation, HumanDecision, Resolution
from meta_project.issues import IssueComment

COMMANDS: dict[str, HumanDecision] = {"/include": "include", "/exclude": "exclude"}
MAINTAINER_ROLES = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
"""Only people with a role in the repository can decide; anyone else's comment is ignored."""


def read_decision(
    escalation: Escalation, comments: Sequence[IssueComment], today: date
) -> Resolution | None:
    """The Maintainer's latest decision on the issue, or None if there is none yet.

    A decision is a comment from someone with a role in the repository holding one command
    on a line of its own. A comment naming both commands decides nothing."""
    for comment in reversed(comments):
        if comment.author_association not in MAINTAINER_ROLES:
            continue
        decisions = {
            COMMANDS[line.strip().lower()]
            for line in comment.body.splitlines()
            if line.strip().lower() in COMMANDS
        }
        if len(decisions) == 1:
            return Resolution(
                decision=decisions.pop(),
                decided_by=comment.author,
                decided_on=comment.created_on,
                source=comment.url,
                recorded_on=today,
            )
    return None


def closing_comment(escalation: Escalation) -> str:
    resolution = escalation.resolution
    if resolution is None:
        raise ValueError(f"Escalation {escalation.id} is not resolved")
    return (
        f"Recorded the decision by {resolution.decided_by}: **{resolution.decision}**. "
        f"It applies from the daily run of {resolution.recorded_on.isoformat()} onwards. "
        f"Closing this issue."
    )
