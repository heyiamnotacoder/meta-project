"""Dummy Studies can never be written into a real Living Meta-analysis (ticket #21).

The guard lives in `evidence`, the only module that writes the evidence store, so it
holds whatever code path tries the write.
"""

from datetime import date
from pathlib import Path

import pytest

from meta_project.evidence import (
    DUMMY_SOURCE,
    ArmCount,
    DateRange,
    EligibilityJudgement,
    Escalation,
    EvidenceError,
    EvidenceStore,
    ExtractionProvenance,
    IncludedStudy,
    LedgerEntry,
    ScreenedRecord,
    TriageJudgement,
)

DEFINITION = """\
id: {id}
title: Test Living Meta-analysis
condition: Test condition
framework: frequentist
model:
  effects: random
reference_treatment: placebo
treatments:
  - id: placebo
    name: Placebo
outcomes:
  - id: responder
    name: Treatment response
    kind: binary
    effect_measure: OR
    better: higher
"""


def _store(tmp_path: Path, lma: str, extra: str = "") -> EvidenceStore:
    folder = tmp_path / lma
    folder.mkdir()
    (folder / "living-meta-analysis.yaml").write_text(
        DEFINITION.format(id=lma) + extra, encoding="utf-8"
    )
    return EvidenceStore(tmp_path)


def _entry(source: str) -> LedgerEntry:
    return LedgerEntry(
        record=ScreenedRecord(
            id=f"{source}:1",
            source=source,
            title="A trial",
            entry_date=date(2026, 11, 2),
            pmid=None,
            doi=None,
            registry_ids=(),
        ),
        search_window=DateRange(date(2026, 11, 1), date(2026, 11, 30)),
        screened_on=date(2026, 12, 1),
        pipeline_version="test",
        triage=TriageJudgement("pass", "Could be an RCT.", "triage-model"),
        eligibility=EligibilityJudgement("include", None, "Eligible.", "eligibility-model"),
    )


def test_a_dummy_record_is_refused_by_a_real_living_meta_analysis(tmp_path: Path) -> None:
    store = _store(tmp_path, "real")

    with pytest.raises(EvidenceError, match="Dummy"):
        store.append_to_screening_ledger("real", [_entry("pubmed"), _entry(DUMMY_SOURCE)])

    with pytest.raises(EvidenceError, match="Dummy"):
        store.add_escalations("real", [_escalation(f"{DUMMY_SOURCE}:1")])

    with pytest.raises(EvidenceError, match="Dummy"):
        store.write_study("real", _included_from(f"{DUMMY_SOURCE}:1"))

    state = store.load("real")
    assert (state.screening_ledger, state.escalations, state.studies) == ((), (), ())


def _included_from(record: str) -> IncludedStudy:
    return IncludedStudy(
        id=record.replace(":", "-"),
        label="A trial",
        outcomes={"responder": (ArmCount("placebo", 1, 10), ArmCount("placebo", 2, 10))},
        extraction=ExtractionProvenance(
            record=record,
            source_kind="abstract",
            source_ref=record,
            extracted_on=date(2026, 12, 2),
            pipeline_version="test",
            model="extraction-model",
        ),
    )


def _escalation(subject: str) -> Escalation:
    return Escalation(
        trigger="uncertain_eligibility",
        subject=subject,
        subject_title="A trial",
        raised_on=date(2026, 12, 1),
        evidence_seen="The eligibility model could not decide.",
    )


def test_a_benchmark_living_meta_analysis_takes_dummy_records(tmp_path: Path) -> None:
    store = _store(tmp_path, "bench", extra="purpose: benchmark\n")

    store.append_to_screening_ledger("bench", [_entry(DUMMY_SOURCE)])

    state = store.load("bench")
    assert state.definition.purpose == "benchmark"
    assert [e.record.source for e in state.screening_ledger] == [DUMMY_SOURCE]
