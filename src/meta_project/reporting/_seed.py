"""The site's Seed block: the Seed's citation, what its licence lets the site show, and the
Seed Reproduction (#9). Only pooled estimates and citations reach the site, never the
Seed's trial-level data."""

from collections.abc import Mapping
from typing import NotRequired, TypedDict

from meta_project.evidence import Republish, SeedMetaAnalysis, SeedReproduction

LICENCE: Mapping[Republish, str] = {
    "derived-estimates-only": (
        "The Seed's licence allows derived estimates and citations only. Its trial-level "
        "data are analysed here but not shown."
    ),
    "arm-level": "The Seed's licence allows its trial-level data to be shown.",
}


class OutcomeReproductionJson(TypedDict):
    outcomeId: str
    matched: int
    total: int
    trace: NotRequired[str]
    notPublished: NotRequired[str]


class SeedJson(TypedDict):
    citation: str
    doi: str
    pmid: NotRequired[str]
    lastSearch: str
    licence: str
    tolerance: str
    reproduction: list[OutcomeReproductionJson]


def seed_json(seed: SeedMetaAnalysis, reproduction: SeedReproduction) -> SeedJson:
    outcomes: list[OutcomeReproductionJson] = []
    for o in reproduction.outcomes:
        entry: OutcomeReproductionJson = {
            "outcomeId": o.outcome,
            "matched": o.matched,
            "total": o.total,
        }
        if o.trace and o.matched < o.total:
            entry["trace"] = o.trace.why
        if o.not_published is not None:
            entry["notPublished"] = o.not_published
        outcomes.append(entry)
    result: SeedJson = {
        "citation": seed.citation,
        "doi": seed.doi,
        "lastSearch": seed.last_search.isoformat(),
        "licence": LICENCE[seed.republish],
        "tolerance": reproduction.tolerance,
        "reproduction": outcomes,
    }
    if seed.pmid:
        result["pmid"] = seed.pmid
    return result
