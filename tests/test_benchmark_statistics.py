"""The Benchmark's statistics part: each engine scored against the saved reference
fixtures (spec #1, Seam 2; ticket #21). The gemtc suite runs MCMC, so the full run is
done once here."""

import json
import shutil
from pathlib import Path

from meta_project.benchmark import GemtcSuite, NetmetaSuite, run_statistics
from meta_project.stats import SamplerSettings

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
    assert (gemtc.reference, gemtc.status) == ("R gemtc", "ran")
    assert {case.name for case in gemtc.cases} == {
        "smoking (common effects)",
        "smoking (random effects)",
    }
    for case in gemtc.cases:
        assert {c.quantity for c in case.checks} == {
            "posterior medians and 95% CrI vs reference",
            "τ",
            "SUCRA",
            "node-split medians",
            "node-split 95% CrI",
            "node-split p-values",
            "node-split verdicts (p < 0.05)",
        }
    assert netmeta.passed and stata.passed and gemtc.passed, (netmeta, stata, gemtc)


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


def test_a_bayesian_run_that_does_not_converge_is_a_failed_case_not_a_crash() -> None:
    too_short = SamplerSettings(chains=2, warmup=10, draws=20, max_draws=40)

    result = GemtcSuite(Path(__file__).parent / "fixtures" / "gemtc", sampler=too_short).run()

    random = next(case for case in result.cases if case.name == "smoking (random effects)")
    [check] = random.checks
    assert check.quantity.startswith("convergence: ")
    assert not random.passed
    assert not result.passed
