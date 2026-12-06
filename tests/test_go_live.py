"""Going live (#23): a pilot is searched daily only once every launch step is done (spec #1,
launch procedure), its PROSPERO record is named on its page, and the made-up Skeletons
leave the site once a pilot is on it (GLOSSARY: Skeleton Living Meta-analysis)."""

import json
import shutil
from datetime import date
from pathlib import Path

import pytest
from test_daily_search import DEFINITION as SEARCHED
from test_daily_search import LMA, FakeLlm, FakeSource, _record
from test_run_problems import FakeIssues

from meta_project.evidence import (
    ArmCount,
    EvidenceError,
    EvidenceStore,
    IncludedStudy,
    SeedReproduction,
)
from meta_project.pipeline import build_site_data, run_daily_update
from meta_project.retrieval import Retriever

REPO = Path(__file__).resolve().parent.parent
PROSPERO = "CRD420261321518"
SEED_LAST_SEARCH = "2023-06-29"

PILOT = f"""\
id: pilot
title: Pilot
condition: Atopic eczema
framework: frequentist
model:
  effects: random
reference_treatment: placebo
treatments:
  - {{id: placebo, name: placebo/vehicle}}
  - {{id: tcs-moderate, name: TCS moderate}}
outcomes:
  - {{id: iga, name: IGA success, kind: binary, effect_measure: OR, better: higher}}
eligibility_rule: Randomised trials of topical treatments for atopic eczema.
{{search}}seed:
  citation: Lax SJ et al. Cochrane Database Syst Rev 2024;CD015064.
  doi: 10.1002/14651858.CD015064.pub2
  pmid: "39105474"
  data: https://doi.org/10.17605/OSF.IO/6UJGA
  last_search: {SEED_LAST_SEARCH}
  republish: derived-estimates-only
"""
SEARCH = f"""\
search:
  seed_last_search: {SEED_LAST_SEARCH}
  queries:
    pubmed: eczema AND randomized
"""
SIGNED_OFF = "  data_signed_off: {by: Maintainer, date: 2026-12-06}\n"
REGISTERED = f"prospero: {PROSPERO}\n"
PROOF_OF_CONCEPT = "proof_of_concept: {by: Maintainer, date: 2026-12-06}\n"


def _searched(definition: str) -> str:
    return definition.replace("{search}", SEARCH)


def _pilot(root: Path, definition: str, reproduced: bool) -> EvidenceStore:
    (root / "pilot" / "studies").mkdir(parents=True)
    (root / "pilot" / "living-meta-analysis.yaml").write_text(definition, encoding="utf-8")
    store = EvidenceStore(root)
    if reproduced:
        store.write_seed_reproduction(
            "pilot", SeedReproduction(run_on=date(2026, 12, 5), tolerance="±0.01", outcomes=())
        )
    return store


def test_a_pilot_goes_live_only_once_its_seed_is_signed_off_reproduced_and_registered(
    tmp_path: Path,
) -> None:
    blocked = _pilot(tmp_path / "blocked", _searched(PILOT), reproduced=False).load("pilot")
    live = _pilot(
        tmp_path / "live", _searched(PILOT) + SIGNED_OFF + REGISTERED, reproduced=True
    ).load("pilot")

    assert blocked.go_live_blockers == (
        "the Maintainer has not signed off the loaded Seed data",
        "Seed Reproduction has not been run",
        "no PROSPERO registration or proof-of-concept start is recorded",
    )
    assert live.go_live_blockers == ()
    assert live.definition.prospero == PROSPERO


def test_a_pilot_can_go_live_unregistered_as_a_recorded_proof_of_concept(
    tmp_path: Path,
) -> None:
    """PROSPERO comes after the proof of concept, by the Maintainer's choice (2026-12-06):
    starting it is recorded like any other launch step."""
    pilot = _pilot(
        tmp_path, _searched(PILOT) + SIGNED_OFF + PROOF_OF_CONCEPT, reproduced=True
    ).load("pilot")

    assert pilot.go_live_blockers == ()
    assert pilot.definition.registration == "proof-of-concept"


def test_a_living_meta_analysis_without_a_search_strategy_or_made_up_is_never_live(
    tmp_path: Path,
) -> None:
    unsearched = PILOT.replace("{search}", "")
    store = _pilot(tmp_path / "evidence", unsearched + SIGNED_OFF + REGISTERED, reproduced=True)
    shutil.copytree(REPO / "evidence" / "skeleton-demo", tmp_path / "evidence" / "skeleton-demo")

    assert store.load("pilot").go_live_blockers == ("it has no Search Strategy",)
    assert store.load("skeleton-demo").go_live_blockers == (
        "it is a Skeleton Living Meta-analysis, made up to test the plumbing",
    )


@pytest.mark.parametrize(
    ("definition", "message"),
    [
        (_searched(PILOT) + REGISTERED.replace(PROSPERO, "42026-1321518"), "PROSPERO"),
        (
            _searched(PILOT).replace(
                f"seed_last_search: {SEED_LAST_SEARCH}", "seed_last_search: 2024-01-01"
            ),
            "seed_last_search",
        ),
    ],
    ids=["not-a-prospero-number", "first-window-not-at-the-seeds-last-search"],
)
def test_a_definition_that_misstates_its_registration_or_first_window_is_refused(
    tmp_path: Path, definition: str, message: str
) -> None:
    store = _pilot(tmp_path, definition, reproduced=False)

    with pytest.raises(EvidenceError, match=message):
        store.load("pilot")


def test_the_daily_update_searches_only_living_meta_analyses_that_are_live(
    tmp_path: Path,
) -> None:
    unregistered = SEARCHED.replace(f"id: {LMA}", "id: not-registered").replace(
        "prospero: CRD420260000001\n", ""
    )
    for lma, definition in [(LMA, SEARCHED), ("not-registered", unregistered)]:
        (tmp_path / lma).mkdir()
        (tmp_path / lma / "living-meta-analysis.yaml").write_text(
            definition + "    pubmed: test condition AND randomized\n", encoding="utf-8"
        )
    store = EvidenceStore(tmp_path)
    pubmed = FakeSource([_record("1", date(2026, 11, 20))])

    report = run_daily_update(
        store,
        date(2026, 12, 3),
        sources={"pubmed": pubmed},
        retriever=Retriever([]),
        llm=FakeLlm(),
        issues=FakeIssues(),
        notices=pubmed,
    )

    assert report.screened == {LMA: 1}
    assert report.not_live == {
        "not-registered": ("no PROSPERO registration or proof-of-concept start is recorded",)
    }
    assert store.load("not-registered").screening_ledger == ()


def test_once_a_pilot_is_published_the_skeletons_leave_the_site_and_its_page_names_prospero(
    tmp_path: Path,
) -> None:
    evidence, out = tmp_path / "evidence", tmp_path / "site"
    store = _pilot(evidence, _searched(PILOT) + SIGNED_OFF + REGISTERED, reproduced=True)
    for n, (events, total) in enumerate([(27, 61), (40, 80)], start=1):
        store.write_study(
            "pilot",
            IncludedStudy(
                id=f"trial-{n}",
                label=f"Trial {n}",
                outcomes={
                    "iga": (ArmCount("tcs-moderate", events, total), ArmCount("placebo", 20, total))
                },
            ),
        )
    shutil.copytree(REPO / "evidence" / "skeleton-demo", evidence / "skeleton-demo")

    build_site_data(evidence, out)

    [published] = json.loads((out / "snapshot.json").read_text())["livingMetaAnalyses"]
    assert published["id"] == "pilot"
    assert published["prospero"] == PROSPERO


@pytest.mark.parametrize("pilot", ["topical-ad", "systemic-ad"])
def test_each_pilot_waits_only_on_the_maintainers_launch_steps(pilot: str) -> None:
    """Its Search Strategy is in place, the same queries for both pilots, from its own
    Seed's last search; signing off the Seed data, the Seed Reproduction and registering on
    PROSPERO are the Maintainer's (docs/go-live.md)."""
    store = EvidenceStore(REPO / "evidence")
    state = store.load(pilot)
    topical = store.load("topical-ad").definition

    search, seed = state.definition.search, state.definition.seed
    assert search is not None and seed is not None and topical.search is not None
    assert search.queries == topical.search.queries
    assert search.seed_last_search == seed.last_search
    assert set(state.go_live_blockers) <= {
        "Seed Reproduction has not been run",
        "the Maintainer has not signed off the loaded Seed data",
        "no PROSPERO registration or proof-of-concept start is recorded",
    }
