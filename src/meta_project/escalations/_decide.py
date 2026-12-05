"""Reading the Maintainer's decision from the Escalation's issue."""

from collections.abc import Sequence
from datetime import date

from meta_project.evidence import Escalation, HumanDecision, Resolution
from meta_project.issues import IssueComment

COMMANDS: dict[str, HumanDecision] = {"/include": "include", "/exclude": "exclude", "/map": "map"}
"""`/map` takes an Outcome id: `/map sae`."""
MAINTAINER_ROLES = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
"""Only people with a role in the repository can decide; anyone else's comment is ignored."""


def read_decision(
    escalation: Escalation, comments: Sequence[IssueComment], today: date
) -> Resolution | None:
    """The Maintainer's latest decision on the Escalation's issue, or None if there is none.

    A decision is a comment from someone with a role in the repository holding one command
    on a line of its own. A comment naming two decisions decides nothing, and so does a
    `/map` naming no Outcome among the Escalation's `map_targets`."""
    for comment in reversed(comments):
        if comment.author_association not in MAINTAINER_ROLES:
            continue
        decisions = {
            decided
            for line in comment.body.splitlines()
            if (decided := _command(line, escalation)) is not None
        }
        if len(decisions) == 1:
            decision, target = decisions.pop()
            return Resolution(
                decision=decision,
                target=target,
                decided_by=comment.author,
                decided_on=comment.created_on,
                source=comment.url,
                recorded_on=today,
            )
    return None


def _command(line: str, escalation: Escalation) -> tuple[HumanDecision, str | None] | None:
    words = line.split()
    decision = COMMANDS.get(words[0].lower()) if words else None
    if decision is None:
        return None
    if decision != "map":
        return (decision, None) if len(words) == 1 else None
    if len(words) == 2 and words[1] in escalation.map_targets:
        return decision, words[1]
    return None


def closing_comment(escalation: Escalation) -> str:
    resolution = escalation.resolution
    if resolution is None:
        raise ValueError(f"Escalation {escalation.id} is not resolved")
    decided = resolution.decision + (
        "" if resolution.target is None else f" to `{resolution.target}`"
    )
    return (
        f"Recorded the decision by {resolution.decided_by}: **{decided}**. "
        f"It applies from the daily run of {resolution.recorded_on.isoformat()} onwards. "
        f"Closing this issue."
    )
