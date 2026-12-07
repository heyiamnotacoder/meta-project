"""Split a signed-off Reference Set into Batches (#92, #89).

Done once, by a fixed seed, before any prompt is tuned: Batches of about 200 records, every
record of one study in one Batch, the included studies spread as evenly as they go, and about
a fifth of the Batches held out, scored only once a Prompt Set is locked.
"""

import json
import random
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._record_snapshot import RecordSnapshot
from meta_project.benchmark._reference_set import (
    ReferenceDecision,
    ReferenceSet,
    by_key,
    check_decisions,
    group_into_studies,
)

BATCHES_FILE = "batches.json"
BATCH_SIZE = 200
HELD_OUT_SHARE = 0.2


@dataclass(frozen=True)
class Batch:
    number: int
    """From 1."""
    held_out: bool
    records: tuple[str, ...]
    """Ledger keys, in the snapshot's order."""


@dataclass(frozen=True)
class Batches:
    living_meta_analysis_id: str
    seed: int
    batch_size: int
    batches: tuple[Batch, ...]


@dataclass
class _Filling:
    number: int
    included: int = 0
    records: int = 0


def split_into_batches(
    reference: ReferenceSet,
    snapshot: RecordSnapshot,
    seed: int,
    batch_size: int = BATCH_SIZE,
    held_out_share: float = HELD_OUT_SHARE,
) -> Batches:
    """`snapshot` is the Record Snapshot the Reference Set decides: every one of its records
    must be decided exactly once, so every record lands in exactly one Batch."""
    lma = reference.living_meta_analysis_id
    if reference.signed_off is None:
        raise BenchmarkError(
            f"{lma}'s Reference Set is not signed off: Batches are split only from the final "
            "Reference Set"
        )
    if snapshot.living_meta_analysis_id != lma:
        raise BenchmarkError(
            f"the Record Snapshot is {snapshot.living_meta_analysis_id}'s, not {lma}'s"
        )
    if problems := check_decisions(snapshot, reference.decisions):
        raise BenchmarkError(
            f"{lma}'s Reference Set has {len(problems)} problems, first: {problems[0]}"
        )
    count = round(len(reference.decisions) / batch_size)
    if round(count * held_out_share) < 1:
        raise BenchmarkError(
            f"{len(reference.decisions)} records make too few Batches of {batch_size} to hold "
            "any out"
        )
    rng = random.Random(seed)
    order = {r.key: i for i, r in enumerate(snapshot.records)}
    units = _units(reference.decisions)
    fillings = [_Filling(n) for n in range(1, count + 1)]
    placed: dict[int, list[str]] = {f.number: [] for f in fillings}

    included = [u for u in units if any(d.decision == "include" for d in u)]
    others = [u for u in units if all(d.decision == "exclude" for d in u)]
    rng.shuffle(included)
    for unit in included:  # one study to each Batch in turn
        target = min(fillings, key=lambda f: (f.included, f.records, f.number))
        target.included += 1
        target.records += len(unit)
        placed[target.number] += [d.key for d in unit]
    rng.shuffle(others)
    for unit in sorted(others, key=len, reverse=True):  # largest first, to the emptiest Batch
        target = min(fillings, key=lambda f: (f.records, f.number))
        target.records += len(unit)
        placed[target.number] += [d.key for d in unit]

    held_out = set(rng.sample(range(1, count + 1), round(count * held_out_share)))
    return Batches(
        living_meta_analysis_id=reference.living_meta_analysis_id,
        seed=seed,
        batch_size=batch_size,
        batches=tuple(
            Batch(n, n in held_out, tuple(sorted(placed[n], key=order.__getitem__)))
            for n in range(1, count + 1)
        ),
    )


def _units(decisions: Sequence[ReferenceDecision]) -> list[list[ReferenceDecision]]:
    """The records of one study together; a record of no study alone."""
    decided = by_key(decisions)
    groups = group_into_studies(list(decided), [lambda k: decided[k].study])
    return [[decided[k] for k in group] for group in groups]


def write_batches(batches: Batches, folder: Path) -> Path:
    """Batches are fixed before tuning starts, so a file already there is never replaced."""
    path = folder / BATCHES_FILE
    if path.exists():
        raise BenchmarkError(f"{path} already holds the Batches; they are fixed, not replaced")
    data = {
        "livingMetaAnalysis": batches.living_meta_analysis_id,
        "seed": batches.seed,
        "batchSize": batches.batch_size,
        "batches": [
            {"number": b.number, "heldOut": b.held_out, "records": list(b.records)}
            for b in batches.batches
        ],
    }
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def read_batches(folder: Path) -> Batches:
    try:
        data = json.loads((folder / BATCHES_FILE).read_text(encoding="utf-8"))
        return Batches(
            living_meta_analysis_id=str(data["livingMetaAnalysis"]),
            seed=int(data["seed"]),
            batch_size=int(data["batchSize"]),
            batches=tuple(
                Batch(int(b["number"]), bool(b["heldOut"]), tuple(str(k) for k in b["records"]))
                for b in data["batches"]
            ),
        )
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise BenchmarkError(f"{folder} holds no readable {BATCHES_FILE}: {error!r}") from error
