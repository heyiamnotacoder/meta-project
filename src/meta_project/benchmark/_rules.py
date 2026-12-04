"""The decision rules the Benchmark's Dummy Studies must cover (spec #1, story 70).

Each rule names the ticket that builds the pipeline stage it tests. Until that stage
exists, the rule has no Dummy Study and the report lists it as awaiting that ticket.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal, Protocol, get_args

DecisionRule = Literal[
    # Escalation triggers: the study is held for a human.
    "uncertain-eligibility",
    "outcome-definition-mismatch",
    "shared-registry-id",
    "retraction",
    # Design rules, applied at extraction.
    "multi-arm",
    "crossover",
    "cluster-rct",
    # Handled automatically as the network grows.
    "partial-reporting",
    "data-not-extractable",
    "new-treatment",
    "not-connected",
    # What counts as evidence.
    "registry-result",
    "preprint",
    # Checks on the whole update.
    "conclusion-flip",
    "new-inconsistency",
]
DECISION_RULES: tuple[DecisionRule, ...] = get_args(DecisionRule)

RuleGroup = Literal[
    "Escalation trigger", "Design rule", "Network growth", "Evidence source", "Update check"
]


@dataclass(frozen=True)
class RuleInfo:
    group: RuleGroup
    description: str
    ticket: str
    """The ticket that builds the pipeline stage this rule is decided in."""
    finished_by: str | None = None
    """A later ticket that builds the rest of the rule, when its first stage is tested
    already. Until then the rule is only partly covered."""


RULES: Mapping[DecisionRule, RuleInfo] = {
    "uncertain-eligibility": RuleInfo(
        "Escalation trigger",
        "Uncertain eligibility holds the study for a human",
        "#11",
        finished_by="#17",  # screening decides "uncertain"; #17 holds it and opens the issue
    ),
    "outcome-definition-mismatch": RuleInfo(
        "Escalation trigger", "An Outcome definition mismatch holds the study", "#17"
    ),
    "shared-registry-id": RuleInfo(
        "Escalation trigger", "A registry ID shared with an Included Study holds the study", "#17"
    ),
    "retraction": RuleInfo(
        "Escalation trigger",
        "A retraction or expression of concern holds the Included Study",
        "#17",
    ),
    "multi-arm": RuleInfo(
        "Design rule", "Multi-arm arms are combined or the shared control is split", "#16"
    ),
    "crossover": RuleInfo(
        "Design rule", "Crossover: paired, else first-period data, else unusable", "#16"
    ),
    "cluster-rct": RuleInfo(
        "Design rule", "Cluster RCT: adjusted estimate, else design effect, else unusable", "#16"
    ),
    "partial-reporting": RuleInfo(
        "Network growth", "A study enters only the Outcomes it reports", "#15"
    ),
    "data-not-extractable": RuleInfo(
        "Network growth", "Reported but not extractable data is listed, not pooled", "#15"
    ),
    "new-treatment": RuleInfo(
        "Network growth", "An eligible new drug becomes a new Treatment", "#15"
    ),
    "not-connected": RuleInfo(
        "Network growth", "A trial that does not connect is included but not pooled", "#15"
    ),
    "registry-result": RuleInfo(
        "Evidence source",
        "A Registry Result counts, then is replaced by its journal publication",
        "#12",  # #13 built the replacement; seeing a Registry Result included needs #12
    ),
    "preprint": RuleInfo("Evidence source", "A preprint is never evidence", "#13"),
    "conclusion-flip": RuleInfo(
        "Update check", "A Conclusion Flip publishes, marked pending human check", "#18"
    ),
    "new-inconsistency": RuleInfo(
        "Update check", "New significant inconsistency holds the whole update", "#18"
    ),
}


class RuleCase(Protocol):
    """Anything that tests one rule: a Dummy Study."""

    @property
    def id(self) -> str: ...
    @property
    def rule(self) -> DecisionRule: ...


CoverageStatus = Literal["covered", "partial", "awaiting"]


@dataclass(frozen=True)
class RuleCoverage:
    rule: DecisionRule
    info: RuleInfo
    dummy_studies: tuple[str, ...]
    """Ids of the Dummy Studies that test this rule."""

    @property
    def status(self) -> CoverageStatus:
        if not self.dummy_studies:
            return "awaiting"
        return "partial" if self.info.finished_by else "covered"

    @property
    def awaiting(self) -> str | None:
        """The ticket this rule still waits for, or None once fully covered."""
        if not self.dummy_studies:
            return self.info.ticket
        return self.info.finished_by


def rule_coverage(cases: Iterable[RuleCase]) -> tuple[RuleCoverage, ...]:
    """Every decision rule, in spec order, with the Dummy Studies that test it."""
    cases = tuple(cases)
    return tuple(
        RuleCoverage(rule, RULES[rule], tuple(c.id for c in cases if c.rule == rule))
        for rule in DECISION_RULES
    )
