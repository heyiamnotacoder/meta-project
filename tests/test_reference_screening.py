"""Reference screening (#92): two reviewers' decision files are checked, reconciled into one
check list for the Maintainer, and, once signed off, split into Batches.

Everything here is in memory or in a temporary folder: a small Record Snapshot built in code
stands in for a Living Meta-analysis's real one.
"""

import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from meta_project.benchmark import (
    Batches,
    BenchmarkError,
    CheckList,
    LoadedSnapshot,
    MaintainerVerdict,
    RecordSnapshot,
    ReferenceDecision,
    ReferenceSet,
    Reviewer,
    SignOff,
    SnapshotRecord,
    check_decisions,
    read_batches,
    read_decisions,
    read_maintainer_verdicts,
    read_reference_set,
    reconcile,
    redraw_check_list,
    settle,
    split_into_batches,
    worklist_chunks,
    write_batches,
    write_check_list,
    write_reference_set,
)
from meta_project.search import Record

LMA = "test-lma"


def _record(n: int) -> SnapshotRecord:
    return SnapshotRecord(
        key=f"pubmed:{n}",
        source="pubmed",
        native_id=str(n),
        kind="journal_article",
        title=f"Record {n}",
        entry_date=date(2026, 1, 1),
        pmid=str(n),
        doi=None,
        registry_ids=(),
        abstract_sha256="0" * 64,
    )


def _snapshot(n_records: int, lma: str = LMA) -> RecordSnapshot:
    return RecordSnapshot(
        living_meta_analysis_id=lma,
        searched_from=date(2025, 1, 1),
        through=date(2026, 12, 5),
        taken_on=date(2026, 12, 6),
        queries={"pubmed": "q"},
        records=tuple(_record(n) for n in range(1, n_records + 1)),
    )


def _include(n: int, study: str, reason: str | None = None) -> ReferenceDecision:
    return ReferenceDecision(f"pubmed:{n}", "include", reason, study, "abstract")


def _exclude(n: int, reason: str = "not randomised", study: str | None = None) -> ReferenceDecision:
    return ReferenceDecision(f"pubmed:{n}", "exclude", reason, study, "abstract")


# --- The validator -----------------------------------------------------------------------


def test_a_complete_decision_file_has_no_problems() -> None:
    decisions = [_include(1, "NCT1"), _exclude(2), _exclude(3)]
    assert check_decisions(_snapshot(3), decisions) == ()


def test_the_validator_lists_every_missing_unknown_twice_decided_and_unreasoned_record() -> None:
    decisions = [
        _include(1, "NCT1"),
        _exclude(2, reason=""),  # an exclusion without a reason
        _exclude(9),  # not in the snapshot
        _exclude(1),  # pubmed:1 decided twice
        ReferenceDecision("pubmed:4", "include", None, None, "abstract"),  # include, no study
    ]
    problems = "\n".join(check_decisions(_snapshot(5), decisions))
    assert "pubmed:3" in problems and "pubmed:5" in problems  # never decided
    assert "pubmed:9" in problems  # unknown
    assert "pubmed:1" in problems  # twice
    assert "pubmed:2" in problems  # no reason
    assert "pubmed:4" in problems  # an include belongs to a study
    assert len(check_decisions(_snapshot(5), decisions)) == 6


def test_a_partial_check_leaves_out_the_records_not_decided_yet() -> None:
    assert check_decisions(_snapshot(5), [_include(1, "NCT1")], partial=True) == ()


def test_an_exclusion_reason_starts_with_its_category() -> None:
    problems = check_decisions(_snapshot(2), [_exclude(1, "a review"), _exclude(2, "   ")])
    assert len(problems) == 2
    assert "pubmed:1" in problems[0] and "not a trial report" in problems[0]
    assert "pubmed:2: an exclusion needs a reason" in problems[1]


def test_a_reviewer_folder_is_read_from_all_its_parts(tmp_path: Path) -> None:
    folder = tmp_path / "reviewer-1"
    folder.mkdir()
    line = {
        "key": "pubmed:1",
        "decision": "include",
        "reason": None,
        "study": "NCT1",
        "read": "full_text",
    }
    (folder / "chunk-001.jsonl").write_text(json.dumps(line) + "\n", encoding="utf-8")
    (folder / "chunk-002.jsonl").write_text(
        json.dumps(
            {
                **line,
                "key": "pubmed:2",
                "decision": "exclude",
                "reason": "not a trial report: a review",
                "study": None,
                "read": "abstract",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    decisions = read_decisions(folder)
    assert [d.key for d in decisions] == ["pubmed:1", "pubmed:2"]
    assert decisions[0].read == "full_text"


def test_a_line_with_an_unknown_decision_is_refused(tmp_path: Path) -> None:
    folder = tmp_path / "reviewer-1"
    folder.mkdir()
    line = {
        "key": "pubmed:1",
        "decision": "maybe",
        "reason": "x",
        "study": None,
        "read": "abstract",
    }
    (folder / "chunk-001.jsonl").write_text(json.dumps(line) + "\n", encoding="utf-8")
    with pytest.raises(BenchmarkError, match="maybe"):
        read_decisions(folder)


# --- reconcile -----------------------------------------------------------------------------


def _reviewers() -> tuple[Reviewer, Reviewer]:
    first = Reviewer(
        "reviewer-1",
        (
            _include(1, "NCT1"),
            _include(2, "NCT1"),  # both say records 1 and 2 report one trial...
            _include(3, "NCT3"),
            _include(4, "smith-2025"),
            _include(5, "NCT5"),  # ...reviewer 1 alone includes 5
            *(_exclude(n) for n in range(6, 31)),
        ),
    )
    second = Reviewer(
        "reviewer-2",
        (
            _include(1, "trial-a"),
            _include(2, "trial-a"),  # same grouping, other labels
            _include(3, "trial-b"),
            _include(4, "trial-b"),  # ...but 2 puts 3 and 4 in one study
            _exclude(5, "population: adults with psoriasis"),
            _include(6, "jones-2026"),  # reviewer 2 alone includes 6
            *(_exclude(n) for n in range(7, 31)),
        ),
    )
    return first, second


def test_reconcile_lists_exactly_the_records_decided_differently() -> None:
    check_list = reconcile(_snapshot(30), *_reviewers(), seed=92, excludes_sampled=5)
    assert [item.keys for item in check_list.disagreements] == [("pubmed:5",), ("pubmed:6",)]
    five = check_list.disagreements[0]
    assert [(v.reviewer, v.decision.decision) for v in five.verdicts] == [
        ("reviewer-1", "include"),
        ("reviewer-2", "exclude"),
    ]


def test_reconcile_lists_studies_the_reviewers_grouped_differently() -> None:
    check_list = reconcile(_snapshot(30), *_reviewers(), seed=92, excludes_sampled=5)
    assert [item.keys for item in check_list.grouped_differently] == [("pubmed:3", "pubmed:4")]


def test_reconcile_lists_every_agreed_include_and_a_seeded_sample_of_agreed_excludes() -> None:
    first, second = _reviewers()
    check_list = reconcile(_snapshot(30), first, second, seed=92, excludes_sampled=5)
    assert [item.keys for item in check_list.agreed_includes] == [
        ("pubmed:1", "pubmed:2"),
        ("pubmed:3", "pubmed:4"),  # one study as far as either reviewer can tell
    ]
    sampled = [item.keys[0] for item in check_list.sampled_excludes]
    assert len(sampled) == 5
    assert set(sampled) <= {f"pubmed:{n}" for n in range(7, 31)}
    again = reconcile(_snapshot(30), first, second, seed=92, excludes_sampled=5)
    assert [i.keys for i in again.sampled_excludes] == [i.keys for i in check_list.sampled_excludes]
    other = reconcile(_snapshot(30), first, second, seed=93, excludes_sampled=5)
    assert [i.keys for i in other.sampled_excludes] != [i.keys for i in check_list.sampled_excludes]
    assert check_list.agreed_excludes == 24


def test_reconcile_refuses_a_decision_file_with_problems() -> None:
    first, second = _reviewers()
    incomplete = Reviewer("reviewer-2", second.decisions[:-1])
    with pytest.raises(BenchmarkError, match="reviewer-2"):
        reconcile(_snapshot(30), first, incomplete, seed=92, excludes_sampled=5)


# --- the Maintainer settles the check list (#93) -------------------------------------------


SIGN_OFF = SignOff("Maintainer", date(2026, 12, 10))


def _check_list() -> CheckList:
    return reconcile(_snapshot(30), *_reviewers(), seed=92, excludes_sampled=5)


def _verdict(item: str, decision: ReferenceDecision, note: str | None = None) -> MaintainerVerdict:
    return MaintainerVerdict(item, decision, note)


def _settling_everything() -> list[MaintainerVerdict]:
    """Verdicts on the disagreements (D1 = record 5, D2 = record 6) and the grouping (G1)."""
    return [
        _verdict("D1", _exclude(5, "population: adults with psoriasis")),
        _verdict("D2", _include(6, "jones-2026"), "an RCT after all"),
        _verdict("G1", _include(3, "NCT3")),
        _verdict("G1", _include(4, "NCT3")),
    ]


def test_settling_keeps_what_both_reviewers_agree_on_and_applies_the_maintainers_verdicts() -> None:
    first, second = _reviewers()
    reference = settle(
        _snapshot(30), first, second, _check_list(), _settling_everything(), SIGN_OFF
    )
    decided = {d.key: d for d in reference.decisions}
    assert [d.key for d in reference.decisions] == [f"pubmed:{n}" for n in range(1, 31)]
    assert decided["pubmed:1"] == first.decisions[0]  # agreed: reviewer 1's line stands
    assert decided["pubmed:5"].decision == "exclude"
    assert decided["pubmed:6"] == _include(6, "jones-2026")
    assert {decided["pubmed:3"].study, decided["pubmed:4"].study} == {"NCT3"}
    assert reference.signed_off == SIGN_OFF


def test_the_maintainer_can_overturn_an_agreed_decision() -> None:
    first, second = _reviewers()
    check_list = _check_list()
    sampled = check_list.sampled_excludes[0]
    overturned = _include(int(sampled.keys[0].split(":")[1]), "NCT99")
    reference = settle(
        _snapshot(30),
        first,
        second,
        check_list,
        [*_settling_everything(), _verdict(sampled.id, overturned)],
        SIGN_OFF,
    )
    assert overturned in reference.decisions


def test_settling_refuses_until_every_disagreement_and_grouping_is_decided() -> None:
    first, second = _reviewers()
    with pytest.raises(BenchmarkError, match="D2, G1"):
        settle(_snapshot(30), first, second, _check_list(), _settling_everything()[:1], SIGN_OFF)


def test_a_verdict_must_name_the_check_list_item_that_holds_its_record() -> None:
    first, second = _reviewers()
    wrong_item = [*_settling_everything()[:1], _verdict("D1", _include(6, "jones-2026"))]
    with pytest.raises(BenchmarkError, match="pubmed:6 is not a record of D1"):
        settle(_snapshot(30), first, second, _check_list(), wrong_item, SIGN_OFF)
    twice = [*_settling_everything(), _verdict("D1", _include(5, "NCT5"))]
    with pytest.raises(BenchmarkError, match="pubmed:5: decided twice"):
        settle(_snapshot(30), first, second, _check_list(), twice, SIGN_OFF)


def test_a_verdict_with_a_problem_is_refused() -> None:
    first, second = _reviewers()
    unreasoned = [ReferenceDecision("pubmed:5", "exclude", None, None, "abstract")]
    verdicts = [_verdict("D1", unreasoned[0]), *_settling_everything()[1:]]
    with pytest.raises(BenchmarkError, match="an exclusion needs a reason"):
        settle(_snapshot(30), first, second, _check_list(), verdicts, SIGN_OFF)


def test_verdicts_are_read_from_their_file(tmp_path: Path) -> None:
    path = tmp_path / "maintainer.jsonl"
    path.write_text(
        json.dumps(
            {
                "item": "D2",
                "key": "pubmed:6",
                "decision": "include",
                "reason": None,
                "study": "jones-2026",
                "read": "abstract",
                "note": "an RCT after all",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert read_maintainer_verdicts(path) == (
        _verdict("D2", _include(6, "jones-2026"), "an RCT after all"),
    )


def test_the_reference_set_is_written_once_and_read_back(tmp_path: Path) -> None:
    first, second = _reviewers()
    reference = settle(
        _snapshot(30), first, second, _check_list(), _settling_everything(), SIGN_OFF
    )
    write_reference_set(reference, tmp_path)
    assert read_reference_set(tmp_path) == reference
    with pytest.raises(BenchmarkError, match="already"):
        write_reference_set(reference, tmp_path)


def _write_reviewer(folder: Path, reviewer: Reviewer) -> None:
    (folder / "reviewers" / reviewer.name).mkdir(parents=True)
    (folder / "reviewers" / reviewer.name / "chunk-001.jsonl").write_text(
        "".join(
            json.dumps(
                {
                    "key": d.key,
                    "decision": d.decision,
                    "reason": d.reason,
                    "study": d.study,
                    "read": d.read,
                }
            )
            + "\n"
            for d in reviewer.decisions
        ),
        encoding="utf-8",
    )


def test_the_check_list_on_file_is_drawn_again_and_must_still_match(tmp_path: Path) -> None:
    first, second = _reviewers()
    for reviewer in (first, second):
        _write_reviewer(tmp_path, reviewer)
    write_check_list(_check_list(), _snapshot(30), tmp_path)
    assert redraw_check_list(tmp_path, _snapshot(30)) == (_check_list(), first, second)
    changed = tmp_path / "reviewers" / "reviewer-2" / "chunk-001.jsonl"
    changed.write_text(changed.read_text().replace('"jones-2026"', '"NCT6"'), encoding="utf-8")
    with pytest.raises(BenchmarkError, match="no longer give the check list on file"):
        redraw_check_list(tmp_path, _snapshot(30))


# --- split ----------------------------------------------------------------------------------


def _reference_set(n_records: int, studies: dict[str, list[int]]) -> ReferenceSet:
    """`studies` names each included study's records; every other record is excluded."""
    study_of = {n: label for label, ns in studies.items() for n in ns}
    decisions = tuple(
        _include(n, study_of[n]) if n in study_of else _exclude(n) for n in range(1, n_records + 1)
    )
    return ReferenceSet(LMA, decisions, SignOff("Maintainer", date(2026, 12, 8)))


def _split(reference: ReferenceSet, seed: int) -> Batches:
    return split_into_batches(reference, _snapshot(len(reference.decisions)), seed=seed)


def _studies() -> dict[str, list[int]]:
    # 11 included studies, some with several records, scattered over 2,000 records.
    return {f"S{i}": [i * 150 + j for j in range(1 + i % 3)] for i in range(1, 12)}


def test_the_same_seed_gives_the_same_batches() -> None:
    reference = _reference_set(2000, _studies())
    first = _split(reference, seed=7)
    assert _split(reference, seed=7) == first
    assert _split(reference, seed=8) != first


def test_batches_cover_every_record_once_at_about_200_each() -> None:
    batches = _split(_reference_set(2000, _studies()), seed=7)
    keys = [k for b in batches.batches for k in b.records]
    assert sorted(keys) == sorted(f"pubmed:{n}" for n in range(1, 2001))
    assert len(batches.batches) == 10
    assert all(195 <= len(b.records) <= 205 for b in batches.batches)


def test_included_studies_are_spread_and_never_span_two_batches() -> None:
    studies = _studies()
    batches = _split(_reference_set(2000, studies), seed=7)
    batch_of = {k: b.number for b in batches.batches for k in b.records}
    per_batch: Counter[int] = Counter()
    for records in studies.values():
        numbers = {batch_of[f"pubmed:{n}"] for n in records}
        assert len(numbers) == 1
        per_batch[numbers.pop()] += 1
    counts = [per_batch[b.number] for b in batches.batches]
    assert max(counts) - min(counts) <= 1


def test_a_joint_report_keeps_the_trials_it_reports_in_one_batch() -> None:
    reference = _reference_set(2000, {"NCT1": [10], "NCT1+NCT2": [900], "NCT2": [1900]})
    batches = _split(reference, seed=7)
    batch_of = {k: b.number for b in batches.batches for k in b.records}
    assert batch_of["pubmed:10"] == batch_of["pubmed:900"] == batch_of["pubmed:1900"]


def test_about_a_fifth_of_the_batches_are_held_out() -> None:
    batches = _split(_reference_set(4400, _studies()), seed=7)
    assert len(batches.batches) == 22
    assert sum(b.held_out for b in batches.batches) == 4


def test_split_refuses_a_reference_set_not_signed_off() -> None:
    unsigned = ReferenceSet(LMA, _reference_set(400, {}).decisions, None)
    with pytest.raises(BenchmarkError, match="signed off"):
        _split(unsigned, seed=7)


def test_split_refuses_a_reference_set_that_decides_a_record_twice() -> None:
    reference = _reference_set(400, {})
    twice = ReferenceSet(
        LMA, (*reference.decisions[:-1], reference.decisions[0]), reference.signed_off
    )
    with pytest.raises(BenchmarkError, match="Reference Set has 2 problems"):
        _split(twice, seed=7)


def test_batches_are_written_once_and_read_back(tmp_path: Path) -> None:
    batches = _split(_reference_set(1000, {"S1": [3, 4]}), seed=7)
    write_batches(batches, tmp_path)
    assert read_batches(tmp_path) == batches
    with pytest.raises(BenchmarkError, match="already"):
        write_batches(batches, tmp_path)


def test_a_reference_set_is_read_from_its_two_files(tmp_path: Path) -> None:
    (tmp_path / "reference-set.json").write_text(
        json.dumps(
            {
                "livingMetaAnalysis": LMA,
                "records": 2,
                "signedOff": {"by": "Maintainer", "date": "2026-12-08"},
            }
        ),
        encoding="utf-8",
    )
    lines = [
        {
            "key": "pubmed:1",
            "decision": "include",
            "reason": None,
            "study": "NCT1",
            "read": "abstract",
        },
        {
            "key": "pubmed:2",
            "decision": "exclude",
            "reason": "not a trial report: a review",
            "study": None,
            "read": "abstract",
        },
    ]
    (tmp_path / "reference-set.jsonl").write_text(
        "".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8"
    )
    reference = read_reference_set(tmp_path)
    assert reference.signed_off == SignOff("Maintainer", date(2026, 12, 8))
    assert [d.decision for d in reference.decisions] == ["include", "exclude"]


# --- worklist ------------------------------------------------------------------------------


def test_the_worklist_holds_each_record_of_both_pilots_once_with_its_pilots() -> None:
    def loaded(ns: range) -> LoadedSnapshot:
        records = tuple(_record(n).with_abstract(f"Abstract {n}") for n in ns)
        return LoadedSnapshot(records=records, changed=(), unavailable=())

    chunks = worklist_chunks(
        {"systemic": loaded(range(1, 6)), "topical": loaded(range(3, 9))}, size=3
    )
    entries = [e for c in chunks for e in c.entries]
    assert [e.record.id for e in entries] == [f"pubmed:{n}" for n in range(1, 9)]
    assert [len(c.entries) for c in chunks] == [3, 3, 2]
    pilots = {e.record.id: e.pilots for e in entries}
    assert pilots["pubmed:1"] == ("systemic",)
    assert pilots["pubmed:4"] == ("systemic", "topical")
    assert pilots["pubmed:8"] == ("topical",)
    assert isinstance(entries[0].record, Record)
