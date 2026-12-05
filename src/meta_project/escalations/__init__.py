"""`escalations`: the rules for raising, explaining and resolving Escalations (#17, ADR-0009).

Pure functions only. The pipeline feeds them the evidence state, newly screened records,
publication notices, extraction's Outcome definition mismatches and issue comments, and
saves what they return through `evidence`.
"""

from meta_project.escalations._apply import with_maintainer_decisions
from meta_project.escalations._decide import MAINTAINER_ROLES, closing_comment, read_decision
from meta_project.escalations._explain import conclusion_flip_issue, issue_for, issues_for
from meta_project.escalations._raise import (
    accepted_despite_inconsistency,
    from_extraction,
    from_inconsistency,
    from_notices,
    from_screening,
)

__all__ = [
    "MAINTAINER_ROLES",
    "accepted_despite_inconsistency",
    "closing_comment",
    "conclusion_flip_issue",
    "from_extraction",
    "from_inconsistency",
    "from_notices",
    "from_screening",
    "issue_for",
    "issues_for",
    "read_decision",
    "with_maintainer_decisions",
]
