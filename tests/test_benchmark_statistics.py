"""The Benchmark's statistics part: each engine scored against the saved reference
fixtures (spec #1, Seam 2; ticket #21)."""

import json
import shutil
from pathlib import Path

from meta_project.benchmark import NetmetaSuite, run_statistics

NETMETA_FIXTURES = Path(__file__).parent / "fixtures" / "netmeta"


def test_each_engine_is_scored_against_every_reference_fixture() -> None:
    netmeta, stata, gemtc = run_statistics()

    assert netmeta.status == "ran"
    assert {case.name for case in netmeta.cases} == {
        f"{fixture} ({effects} effects)"
        for fixture in ("migraine", "edge-cases")
        for effects in ("common", "random")
    }
    for case in netmeta.cases:
        quantities = {check.quantity for check in case.checks}
        assert {"league table (odds ratios)", "tau²", "I²", "P-scores", "node-splits"} <= quantities
    # Stata's own published output, and R metafor's REML on the larger migraine network.
    assert (stata.reference, stata.status) == ("Stata multivariate REML", "ran")
    assert {case.name for case in stata.cases} == {
        "smoking (Stata network, White 2015)",
        "migraine (R metafor REML)",
    }
    assert netmeta.passed and stata.passed, (netmeta, stata)
    # An engine still being built is listed, naming the ticket that brings it.
    assert (gemtc.reference, gemtc.status, gemtc.awaiting) == ("R gemtc", "pending", "#8")


def test_an_estimate_outside_tolerance_is_scored_as_a_failure(tmp_path: Path) -> None:
    shutil.copy(NETMETA_FIXTURES / "edge-cases.json", tmp_path / "edge-cases.json")
    reference = json.loads((tmp_path / "edge-cases.json").read_text())
    reference["random"]["league"][0]["log_or"] += 0.05
    (tmp_path / "edge-cases.json").write_text(json.dumps(reference))

    result = NetmetaSuite(tmp_path, fixtures=("edge-cases",)).run()

    by_name = {case.name: case for case in result.cases}
    random, common = by_name["edge-cases (random effects)"], by_name["edge-cases (common effects)"]
    [league] = [c for c in random.checks if c.quantity == "league table (odds ratios)"]
    assert not league.passed
    assert league.max_difference > league.tolerance
    assert not random.passed
    assert common.passed
