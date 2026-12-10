"""Reference Extraction (#98, ADR-0030): the checked data an extraction Tuning Run (#99)
scores against, made by two blind extractors and settled.

Seam 1: a small signed-off Reference Set and its Batches, study files in the evidence
store's real YAML format, and source text from a fake provider.
"""

from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml

from meta_project.benchmark import (
    Batch,
    Batches,
    BenchmarkError,
    ExtractionPlan,
    ExtractionVerdict,
    Extractor,
    RecordSnapshot,
    ReferenceDecision,
    ReferenceSet,
    SignOff,
    SnapshotRecord,
    SourceStamp,
    check_extractions,
    compare_extractions,
    load_reference_extraction,
    plan_reference_extraction,
    read_extraction_check_list,
    read_extraction_plan,
    read_extractor,
    settle_extraction,
    stale_verdicts,
    trials_in_network,
    tuning_network,
    write_extraction_check_list,
    write_extraction_plan,
    write_settled_extraction,
    write_source_texts,
)
from meta_project.evidence import (
    ArmMean,
    EvidenceStore,
    LivingMetaAnalysisDefinition,
    ScreenedRecord,
    treatments_of,
)
from meta_project.retrieval import Retriever, SourceText

LMA = "test-lma"
DEFINITION = f"""\
id: {LMA}
title: Reference extraction test
condition: Test condition
framework: frequentist
model:
  effects: common
reference_treatment: placebo
treatments:
  - id: placebo
    name: Placebo
  - id: drug-a-10mg
    name: Drug A 10 mg
outcomes:
  - id: clear
    name: Clear skin
    kind: binary
    effect_measure: OR
    better: higher
  - id: itch
    name: Itch, change from baseline
    kind: continuous
    effect_measure: MD
    better: lower
  - id: flare
    name: Flares
    kind: binary
    effect_measure: OR
    better: lower
eligibility_rule: Any drug vs placebo.
"""


# --- The plan: which trials, from which record, tuning or held out -------------------------
def _record(n: int, kind: str = "journal_article", day: int = 1) -> SnapshotRecord:
    return SnapshotRecord(
        key=f"{'clinicaltrials.gov' if kind == 'registry_result' else 'pubmed'}:{n}",
        source="pubmed",
        native_id=str(n),
        kind=kind,  # type: ignore[arg-type]
        title=f"Record {n}",
        entry_date=date(2025, 1, day),
        pmid=str(n),
        doi=None,
        registry_ids=(),
        abstract_sha256="0" * 64,
    )


# Records 1-9: what each is, and the trial label its reviewers gave it.
RECORDS = [
    _record(1, day=5),  # NCT01: a later report
    _record(2, "registry_result", day=1),  # NCT01: posted results, before any article
    _record(3, day=3),  # NCT01: its first journal article
    _record(4, day=2),  # NCT02: a Seed trial
    _record(5, day=2),  # NCT03+NCT04: twin trials' joint report
    _record(6, day=4),  # NCT03: a report of one twin alone
    _record(7, "registry_result", day=2),  # NCT05: posted results only
    _record(8, day=1),  # excluded: a review
    _record(9, day=6),  # NCT05: a protocol, excluded
]
LABELS = {1: "NCT01", 2: "NCT01", 3: "NCT01", 4: "NCT02", 5: "NCT03+NCT04", 6: "NCT03", 7: "NCT05"}
EXCLUDED = {8: (None, "not a trial report: review"), 9: ("NCT05", "no results: protocol")}


def _key(n: int) -> str:
    return RECORDS[n - 1].key


SNAPSHOT = RecordSnapshot(
    living_meta_analysis_id=LMA,
    searched_from=date(2024, 1, 1),
    through=date(2026, 12, 5),
    taken_on=date(2026, 12, 6),
    queries={"pubmed": "q"},
    records=tuple(RECORDS),
)
REFERENCE_SET = ReferenceSet(
    LMA,
    tuple(
        ReferenceDecision(_key(n), "include", None, LABELS[n], "abstract")
        if n in LABELS
        else ReferenceDecision(_key(n), "exclude", EXCLUDED[n][1], EXCLUDED[n][0], "abstract")
        for n in range(1, 10)
    ),
    SignOff("Maintainer", date(2026, 12, 10)),
)
BATCHES = Batches(
    LMA,
    seed=93,
    batch_size=200,
    batches=(
        Batch(1, False, tuple(_key(n) for n in (1, 2, 3, 4, 8))),
        Batch(2, True, tuple(_key(n) for n in (5, 6, 7, 9))),
    ),
)


def _plan() -> ExtractionPlan:
    return plan_reference_extraction(REFERENCE_SET, BATCHES, SNAPSHOT, seed_trials={"nct02 "})


def _stamped() -> ExtractionPlan:
    """The plan once each study's source text is fetched."""
    plan = _plan()
    return replace(
        plan,
        studies=tuple(
            replace(s, source=SourceStamp("abstract", s.record, "0" * 64)) for s in plan.studies
        ),
    )


def test_each_trial_new_to_the_network_is_planned_from_its_first_journal_article() -> None:
    plan = _plan()

    assert [(s.study, s.trial, s.record, s.split) for s in plan.studies] == [
        # The first journal article replaces the earlier posted results, as in the daily run.
        ("nct01", "NCT01", _key(3), "tuning"),
        # One twin has a report of its own; the joint report gives one study per record.
        ("nct03", "NCT03", _key(6), "held-out"),
        ("nct05", "NCT05", _key(7), "held-out"),
    ]
    assert [(o.trial, o.reason.split(":")[0]) for o in plan.left_out] == [
        ("NCT02", "a Seed trial"),
        ("NCT04", "only in a joint report"),
    ]


def test_trials_in_the_network_are_the_stores_registry_ids_and_a_listed_seeds(
    tmp_path: Path,
) -> None:
    listed = tmp_path / "seed-trials.txt"
    listed.write_text("# Cochrane trials\nNCT07  # Smith 2019\n\n", encoding="utf-8")

    assert trials_in_network([], listed) == {"NCT07"}


def test_the_plan_is_written_once_and_read_back(tmp_path: Path) -> None:
    plan = _plan()
    # The rule's record may be swapped by hand, before any text is fetched, saying why.
    chosen = replace(plan.studies[0], record=_key(1), note="Record 3 reports no outcomes.")
    plan = replace(plan, studies=(chosen, *plan.studies[1:]))
    write_extraction_plan(plan, tmp_path)

    assert read_extraction_plan(tmp_path) == plan
    with pytest.raises(BenchmarkError, match="already"):
        write_extraction_plan(plan, tmp_path)


class Texts:
    def __init__(self, text: str = "Results: 30/100 clear on drug A.") -> None:
        self.text = text

    def find(self, record: ScreenedRecord) -> SourceText | None:
        return SourceText("abstract", record.id, f"{self.text} ({record.id})")


def test_each_planned_study_gets_the_text_retrieval_finds_and_its_hash_is_kept(
    tmp_path: Path,
) -> None:
    folder, texts = tmp_path / "reference", tmp_path / "texts"
    write_extraction_plan(_plan(), folder)

    changed = write_source_texts(folder, SNAPSHOT, Retriever([Texts()]), texts)

    assert changed == ()
    first = read_extraction_plan(folder).studies[0]
    assert first.source is not None and first.source.kind == "abstract"
    assert "30/100 clear" in (texts / "nct01.md").read_text(encoding="utf-8")
    # A text that changes after the extractors read it is reported, never swapped in.
    changed = write_source_texts(folder, SNAPSHOT, Retriever([Texts("New text.")]), texts)
    assert [c.study for c in changed] == ["nct01", "nct03", "nct05"]
    assert read_extraction_plan(folder).studies[0].source == first.source
    assert "30/100 clear" in (texts / "nct01.md").read_text(encoding="utf-8")
    # A page lost since (it is not committed) is written again from the same text.
    (texts / "nct01.md").unlink()
    write_source_texts(folder, SNAPSHOT, Retriever([Texts()]), texts)
    assert "30/100 clear" in (texts / "nct01.md").read_text(encoding="utf-8")


# --- Two extractors, their differences, and settling them -----------------------------------
def _rob2(level: str = "low") -> dict[str, Any]:
    domains = [
        "randomisation",
        "deviations_from_intended_interventions",
        "missing_outcome_data",
        "measurement_of_the_outcome",
        "selection_of_the_reported_result",
    ]
    return {"overall": level, "domains": dict.fromkeys(domains, level)}


def _study(study: str, **changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": study,
        "label": study.upper(),
        "design": "parallel",
        "outcomes": {
            "clear": [
                {"treatment": "drug-a-10mg", "events": 30, "total": 100},
                {"treatment": "placebo", "events": 10, "total": 100},
            ],
            "itch": [
                {"treatment": "drug-a-10mg", "mean": -3.1, "sd": 2.2, "total": 100},
                {"treatment": "placebo", "mean": -1.2, "sd": 2.0, "total": 100},
            ],
        },
        "sources": {
            "clear": {"file": "pubmed:3", "rows": [], "note": "Table 2, week 16"},
            "itch": {"file": "pubmed:3", "rows": [], "note": "Table 3, week 16"},
        },
        "rob2": {"clear": _rob2(), "itch": _rob2()},
    }
    return data | changes


NEW_DRUG = {"id": "drug-b-5mg", "name": "Drug B 5 mg", "version": "reference-extraction"}


def _write_extractor(folder: Path, studies: list[dict[str, Any]], treatments: list[Any]) -> Path:
    (folder / "studies").mkdir(parents=True)
    for study in studies:
        (folder / "studies" / f"{study['id']}.yaml").write_text(
            yaml.safe_dump(study, sort_keys=False), encoding="utf-8"
        )
    if treatments:
        (folder / "treatments.yaml").write_text(
            yaml.safe_dump({"treatments": treatments}, sort_keys=False), encoding="utf-8"
        )
    return folder


@pytest.fixture
def definition(tmp_path: Path) -> LivingMetaAnalysisDefinition:
    folder = tmp_path / "evidence" / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    return EvidenceStore(tmp_path / "evidence").load(LMA).definition


def _drug_b(study: str) -> dict[str, Any]:
    """`study` with a new drug's arm in place of drug A's, on the clear Outcome only."""
    data = _study(study)
    data["outcomes"]["clear"][0] = {"treatment": "drug-b-5mg", "events": 28, "total": 90}
    return data


@pytest.fixture
def extractors(tmp_path: Path) -> tuple[Path, Path]:
    first = _write_extractor(
        tmp_path / "extractor-1",
        [_study("nct01"), _drug_b("nct03"), _study("nct05", report="registry_result")],
        [NEW_DRUG | {"study": "nct03"}],
    )
    second_nct01 = _study("nct01", design="parallel")
    # Placebo's mean within rounding (agrees); drug A's itch SD misread (differs).
    second_nct01["outcomes"]["itch"] = [
        {"treatment": "drug-a-10mg", "mean": -3.1, "sd": 2.7, "total": 100},
        {"treatment": "placebo", "mean": -1.24, "sd": 2.0, "total": 100},
    ]
    second_nct01["rob2"]["clear"] = _rob2("some-concerns")
    second_nct01["rob2"]["itch"] = _rob2("high")
    # The other extractor found no usable itch data in NCT03 and mapped nothing new.
    second_nct03 = _drug_b("nct03")
    del second_nct03["outcomes"]["itch"], second_nct03["sources"]["itch"]
    del second_nct03["rob2"]["itch"]
    second_nct03["not_extractable"] = {"itch": "Only a p-value is reported."}
    second = _write_extractor(
        tmp_path / "extractor-2",
        [
            second_nct01,
            second_nct03,
            _study(
                "nct05",
                design="crossover",
                report="registry_result",
                not_extractable={"flare": "Only a p-value is reported."},
            ),
        ],
        [NEW_DRUG | {"study": "nct03"}],
    )
    return first, second


def test_an_extractors_work_is_checked_against_the_plan_and_the_network(
    tmp_path: Path, definition: LivingMetaAnalysisDefinition
) -> None:
    folder = _write_extractor(
        tmp_path / "extractor-x",
        [_study("nct01"), _drug_b("nct03"), _study("unplanned"), _study("nct05", rob2={})],
        [],
    )

    problems = check_extractions(_plan(), definition, SNAPSHOT, folder)

    assert any("nct03" in p and "drug-b-5mg" in p for p in problems)  # not in its network
    assert any("unplanned" in p and "not planned" in p for p in problems)
    assert any("nct05" in p and "RoB 2" in p for p in problems)
    # Its record is a Registry Result, so it is one, whatever text it was read from.
    assert any("nct05" in p and "registry_result" in p for p in problems)
    assert not any("nct01" in p for p in problems)
    assert check_extractions(_plan(), definition, SNAPSHOT, folder, partial=True) == problems
    assert any(
        "nct01" in p and "no study file" in p
        for p in check_extractions(
            _plan(), definition, SNAPSHOT, _write_extractor(tmp_path / "empty", [], [])
        )
    )


def test_the_compare_lists_every_difference_and_nothing_else(
    extractors: tuple[Path, Path], definition: LivingMetaAnalysisDefinition
) -> None:
    first, second = _read(extractors, definition)

    items = compare_extractions(_plan(), first, second)

    assert [(i.id, i.difference) for i in items] == [
        ("nct01:itch", "different_numbers"),
        ("nct01:clear:rob2", "rob2"),
        ("nct01:itch:rob2", "rob2"),
        ("nct03:itch", "data_or_not"),
        ("nct05:design", "design"),
        ("nct05:flare", "reported_or_not"),
    ]


def _read(
    extractors: tuple[Path, Path], definition: LivingMetaAnalysisDefinition
) -> tuple[Extractor, Extractor]:
    first, second = (read_extractor(e, _plan(), definition, SNAPSHOT) for e in extractors)
    return first, second


def _verdicts(**overrides: ExtractionVerdict) -> list[ExtractionVerdict]:
    verdicts = {
        "nct01:itch": ExtractionVerdict("nct01:itch", "extractor-2", "agent", "Table 3: SD 2.7"),
        "nct01:clear:rob2": ExtractionVerdict("nct01:clear:rob2", "extractor-2", "agent", "Open"),
        "nct01:itch:rob2": ExtractionVerdict("nct01:itch:rob2", "extractor-1", "agent", "Blind"),
        "nct03:itch": ExtractionVerdict(
            "nct03:itch",
            "given",
            "Maintainer",
            "Use the week 12 means.",
            {
                "outcome": [
                    {"treatment": "drug-b-5mg", "mean": -2.0, "sd": 1.5, "total": 90},
                    {"treatment": "placebo", "mean": -1.0, "sd": 1.5, "total": 100},
                ],
                "source": {"file": "pubmed:6", "rows": [], "note": "Figure 2"},
                "rob2": _rob2("high"),
            },
        ),
        "nct05:design": ExtractionVerdict("nct05:design", "extractor-1", "Maintainer", "Parallel."),
        "nct05:flare": ExtractionVerdict("nct05:flare", "extractor-2", "agent", "Table 4: P only"),
    }
    return list((verdicts | overrides).values())


def test_settling_keeps_agreed_data_and_applies_each_verdict(
    extractors: tuple[Path, Path], definition: LivingMetaAnalysisDefinition, tmp_path: Path
) -> None:
    first, second = _read(extractors, definition)
    plan = _stamped()

    settled = settle_extraction(plan, first, second, _check_list(plan, first, second), _verdicts())

    nct01, nct03, nct05 = settled.studies
    assert nct01.outcomes["itch"] == (
        ArmMean("drug-a-10mg", -3.1, 2.7, 100),
        ArmMean("placebo", -1.24, 2.0, 100),
    )
    # Taking one extractor's numbers leaves RoB 2 to its own verdict.
    assert nct01.rob2["itch"].overall == "low"
    assert nct01.rob2["clear"].overall == "some-concerns"
    assert treatments_of(nct03.outcomes["itch"]) == ("drug-b-5mg", "placebo")
    assert nct03.rob2["itch"].overall == "high" and "itch" not in nct03.reported_without_data
    assert nct05.design == "parallel" and "flare" in nct05.reported_without_data
    assert [t.id for t in settled.treatments] == ["drug-b-5mg"]


def _check_list(plan: ExtractionPlan, first: Extractor, second: Extractor) -> Any:
    return compare_extractions(plan, first, second)


def test_settling_refuses_anything_not_settled_from_the_current_differences(
    extractors: tuple[Path, Path], definition: LivingMetaAnalysisDefinition, tmp_path: Path
) -> None:
    first, second = _read(extractors, definition)
    plan, verdicts = _stamped(), _verdicts()
    write_extraction_check_list(_check_list(plan, first, second), tmp_path)
    check_list = read_extraction_check_list(tmp_path)

    with pytest.raises(BenchmarkError, match="nct05:flare: not settled"):
        settle_extraction(plan, first, second, check_list, verdicts[:-1])
    stray = ExtractionVerdict("nct01:clear", "extractor-2", "agent", "?")
    with pytest.raises(BenchmarkError, match="nct01:clear: no such difference"):
        settle_extraction(plan, first, second, check_list, [*verdicts, stray])
    # Verdicts are for the check list they were written from, and the texts stamped.
    with pytest.raises(BenchmarkError, match="out of date"):
        settle_extraction(plan, first, second, check_list[1:], verdicts)
    with pytest.raises(BenchmarkError, match="no source text"):
        settle_extraction(_plan(), first, second, check_list, verdicts)
    # An Outcome given with data and its RoB 2 taken away.
    given = next(v for v in verdicts if v.item == "nct03:itch")
    bare = dict(given.value or {}) | {"rob2": None}
    with pytest.raises(BenchmarkError, match="no RoB 2"):
        settle_extraction(
            plan,
            first,
            second,
            check_list,
            _verdicts(**{"nct03:itch": replace(given, value=bare)}),
        )


def test_the_signed_off_extraction_is_what_a_tuning_run_reads(
    extractors: tuple[Path, Path], definition: LivingMetaAnalysisDefinition, tmp_path: Path
) -> None:
    root = tmp_path / "reference"
    folder = root / LMA
    first, second = _read(extractors, definition)
    plan = _stamped()
    write_extraction_plan(plan, folder)
    # Not signed off yet: no tuning run reads it, and it adds nothing to the network.
    with pytest.raises(BenchmarkError, match="not signed off"):
        load_reference_extraction(folder, definition, SNAPSHOT, "tuning")
    assert tuning_network(definition, root) == definition

    check_list = _check_list(plan, first, second)
    settled = settle_extraction(plan, first, second, check_list, _verdicts())
    write_settled_extraction(settled, folder, SignOff("Maintainer", date(2026, 12, 12)))

    assert "drug-b-5mg" in [t.id for t in tuning_network(definition, root).treatments]
    tuning = load_reference_extraction(folder, definition, SNAPSHOT, "tuning")
    held_out = load_reference_extraction(folder, definition, SNAPSHOT, "held-out")
    assert [s.reference.id for s in tuning.studies] == ["nct01"]
    assert [s.reference.id for s in held_out.studies] == ["nct03", "nct05"]
    assert read_extraction_plan(folder).signed_off == SignOff("Maintainer", date(2026, 12, 12))
    # Settled data is the answer key: it is written once.
    with pytest.raises(BenchmarkError, match="already"):
        write_settled_extraction(settled, folder, SignOff("Maintainer", date(2026, 12, 12)))


def test_a_given_answer_of_no_data_takes_the_outcomes_rob2_with_it(
    extractors: tuple[Path, Path], definition: LivingMetaAnalysisDefinition
) -> None:
    first, second = _read(extractors, definition)
    plan = _stamped()
    no_data = ExtractionVerdict(
        "nct03:itch", "given", "Maintainer", "Week 24 only.", {"not_extractable": "Week 24 only."}
    )

    settled = settle_extraction(
        plan, first, second, _check_list(plan, first, second), _verdicts(**{"nct03:itch": no_data})
    )

    nct03 = settled.studies[1]
    assert "itch" not in nct03.outcomes and "itch" not in nct03.rob2
    assert "itch" in nct03.reported_without_data


def test_a_verdict_whose_difference_changed_since_is_stale(
    extractors: tuple[Path, Path], definition: LivingMetaAnalysisDefinition
) -> None:
    first, second = _read(extractors, definition)
    before = _check_list(_plan(), first, second)
    changed = replace(before[0], second="something else")

    assert stale_verdicts(before, [changed, *before[1:]], _verdicts()) == ("nct01:itch",)
    assert stale_verdicts(before, before, _verdicts()) == ()
