"""Record Snapshot (#91): a Living Meta-analysis's search over its whole Proof of Concept
window, frozen.

The search sources and the abstract lookups are in-memory fakes; the evidence store is a
real one in a temporary folder, to show the snapshot never writes to it.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

import pytest

from meta_project.benchmark import (
    BenchmarkError,
    read_record_snapshot,
    snapshot_living_meta_analysis,
)
from meta_project.evidence import EvidenceStore
from meta_project.search import Record, SearchWindow

LMA = "test-lma"
SEED_LAST_SEARCH = date(2026, 1, 1)
THROUGH = date(2026, 3, 31)

DEFINITION = f"""\
id: {LMA}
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
eligibility_rule: Randomised trials of any systemic drug vs placebo in adults with the condition.
search:
  seed_last_search: {SEED_LAST_SEARCH.isoformat()}
  queries:
    pubmed: test condition AND randomized
    europepmc: TITLE_ABS:(test condition) AND randomized
    clinicaltrials.gov: AREA[Condition]test condition
"""


@dataclass
class FakeSource:
    """Returns every record whose entry date falls in the window, and looks records up by
    their own id, as the real adapters do."""

    records: list[Record]
    every_window: list[Record] = field(default_factory=list)
    """Records returned in every window, whatever their date."""
    windows: list[SearchWindow] = field(default_factory=list)

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        self.windows.append(window)
        dated = [r for r in self.records if window.start <= r.entry_date <= window.end]
        return [*dated, *self.every_window]

    def fetch(self, native_ids: Sequence[str]) -> list[Record]:
        return [r for r in [*self.records, *self.every_window] if r.native_id in native_ids]


def _article(pmid: str, entry_date: date, **changes: object) -> Record:
    record = Record(
        source="pubmed",
        native_id=pmid,
        title=f"Trial {pmid}",
        abstract=f"Abstract of trial {pmid}.",
        entry_date=entry_date,
        pmid=pmid,
        doi=f"10.1000/{pmid}",
    )
    return replace(record, **changes)  # type: ignore[arg-type]


def _store(tmp_path: Path) -> EvidenceStore:
    folder = tmp_path / "evidence" / LMA
    folder.mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    return EvidenceStore(tmp_path / "evidence")


def _digest(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _sources() -> dict[str, FakeSource]:
    pubmed = FakeSource(
        [
            _article("1", date(2026, 1, 5), registry_ids=("NCT00000001",)),
            _article("2", date(2026, 2, 20)),
            # Names NCT00000003 without reporting it, as a review would.
            _article("3", date(2026, 3, 30), registry_ids=("NCT00000003",)),
        ]
    )
    europepmc = FakeSource(
        [
            # PubMed's record 1 again, found through Europe PMC: same PMID.
            replace(_article("1", date(2026, 1, 6)), source="europepmc", native_id="MED/1"),
        ],
        every_window=[
            # Found again in every window: still one record.
            Record(
                source="europepmc",
                native_id="AGR/AGR9",
                title="Gammadrug in the test condition",
                abstract="Found only in Europe PMC.",
                entry_date=date(2026, 3, 1),
                doi="10.2000/agr9",
            ),
        ],
    )
    registry = FakeSource(
        [
            Record(
                source="clinicaltrials.gov",
                native_id=f"NCT0000000{n}",
                title=f"Registry entry {n}",
                abstract=f"Posted results of trial {n}.",
                entry_date=date(2026, 2, 1),
                registry_ids=(f"NCT0000000{n}",),
                kind="registry_result",
            )
            for n in (1, 3)
        ]
    )
    return {"pubmed": pubmed, "europepmc": europepmc, "clinicaltrials.gov": registry}


def test_a_snapshot_holds_each_record_once_across_sources_and_windows_and_writes_no_evidence(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    before = _digest(tmp_path / "evidence")
    sources = _sources()
    out = tmp_path / "reference"

    snapshot = snapshot_living_meta_analysis(
        store, LMA, sources, through=THROUGH, taken_on=date(2026, 4, 1), out=out
    )

    assert _digest(tmp_path / "evidence") == before
    # The whole window in one sitting, in the daily search's 30-day windows.
    windows = sources["pubmed"].windows
    assert (windows[0].start, windows[-1].end) == (SEED_LAST_SEARCH, THROUGH)
    assert [r.key for r in snapshot.records] == [
        "pubmed:1",
        "clinicaltrials.gov:NCT00000001",
        "clinicaltrials.gov:NCT00000003",
        "pubmed:2",
        "europepmc:AGR/AGR9",
        "pubmed:3",
    ]
    # Both Registry Results are kept, though articles 1 and 3 name their trials: only
    # screening can tell that article 3 merely cites its trial, and the daily run would
    # screen Registry Result 3 once article 3 was excluded.
    assert snapshot.queries == {
        "pubmed": "test condition AND randomized",
        "europepmc": "TITLE_ABS:(test condition) AND randomized",
        "clinicaltrials.gov": "AREA[Condition]test condition",
    }
    assert (snapshot.searched_from, snapshot.through) == (SEED_LAST_SEARCH, THROUGH)
    assert read_record_snapshot(out / LMA) == snapshot


def test_the_committed_snapshot_holds_identifiers_and_a_hash_never_the_abstract(
    tmp_path: Path,
) -> None:
    out = tmp_path / "reference"
    snapshot_living_meta_analysis(
        _store(tmp_path), LMA, _sources(), through=THROUGH, taken_on=date(2026, 4, 1), out=out
    )

    written = "".join(p.read_text(encoding="utf-8") for p in (out / LMA).iterdir())
    assert "Abstract of trial" not in written
    first = read_record_snapshot(out / LMA).records[0]
    assert (first.pmid, first.doi, first.title, first.entry_date) == (
        "1",
        "10.1000/1",
        "Trial 1",
        date(2026, 1, 5),
    )
    assert first.abstract_sha256 == hashlib.sha256(b"Abstract of trial 1.").hexdigest()


def test_a_snapshot_is_never_overwritten(tmp_path: Path) -> None:
    store, out = _store(tmp_path), tmp_path / "reference"
    snapshot_living_meta_analysis(
        store, LMA, _sources(), through=THROUGH, taken_on=date(2026, 4, 1), out=out
    )

    with pytest.raises(BenchmarkError, match="already"):
        snapshot_living_meta_analysis(
            store, LMA, _sources(), through=THROUGH, taken_on=date(2026, 4, 2), out=out
        )


def test_loading_fetches_every_abstract_again_and_flags_any_that_changed_or_went(
    tmp_path: Path,
) -> None:
    out = tmp_path / "reference"
    snapshot_living_meta_analysis(
        _store(tmp_path), LMA, _sources(), through=THROUGH, taken_on=date(2026, 4, 1), out=out
    )
    later = _sources()
    pubmed = later["pubmed"]
    pubmed.records = [
        replace(pubmed.records[0], abstract="A corrected abstract of trial 1."),
        *pubmed.records[2:],  # record 2 was withdrawn from PubMed
    ]

    loaded = read_record_snapshot(out / LMA).load(later)

    assert [r.id for r in loaded.records] == [
        "pubmed:1",
        "clinicaltrials.gov:NCT00000001",
        "clinicaltrials.gov:NCT00000003",
        "pubmed:2",
        "europepmc:AGR/AGR9",
        "pubmed:3",
    ]
    by_id = {r.id: r for r in loaded.records}
    assert by_id["pubmed:1"].abstract == "A corrected abstract of trial 1."
    assert by_id["europepmc:AGR/AGR9"].abstract == "Found only in Europe PMC."
    # The frozen identity is kept, whatever the source says now.
    assert by_id["pubmed:1"].entry_date == date(2026, 1, 5)
    assert by_id["pubmed:2"].abstract == ""
    assert loaded.changed == ("pubmed:1",)
    assert loaded.unavailable == ("pubmed:2",)


def test_a_snapshot_cannot_reach_past_the_day_it_is_taken(tmp_path: Path) -> None:
    with pytest.raises(BenchmarkError, match="before the day"):
        snapshot_living_meta_analysis(
            _store(tmp_path),
            LMA,
            _sources(),
            through=THROUGH,
            taken_on=date(2026, 3, 30),
            out=tmp_path / "reference",
        )
