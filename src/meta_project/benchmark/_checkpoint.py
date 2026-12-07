"""What a hand run has done so far, kept on disk so a stopped run carries on (#22, #94).

A run on a Claude subscription can be stopped by the plan's usage limit (ADR-0020), and one
on an API key by the Spending Cap (ADR-0006). A back-test's blind copy and a Tuning Run's
results live in memory (ADR-0008, ADR-0025), so without this a stop would lose every
screening call already made.
"""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.evidence import LedgerEntry, append_to_ledger, read_ledger

LEDGER_FILE = "screened.jsonl"
NOTES_FILE = "notes.jsonl"


class Checkpoint:
    """A folder holding one run's screened records, notes about them, and what run they
    belong to (`identity`: for a back-test, its Living Meta-analysis, window, queries,
    eligibility rule and screening version). A run under anything else would mix two runs
    in one report, so it is refused."""

    def __init__(self, folder: Path, kind: str = "back-test") -> None:
        self.folder = folder
        self.kind = kind
        """What runs here, as messages name it; also names the identity file."""

    def resume(self, identity: Mapping[str, Any]) -> tuple[LedgerEntry, ...]:
        """The records screened so far for the run `identity` describes, starting the
        checkpoint if there is none. Never writes into a folder that isn't one."""
        identity_file = self.folder / f"{self.kind.replace(' ', '-')}.json"
        if identity_file.is_file():
            saved = json.loads(identity_file.read_text(encoding="utf-8"))
            changed = sorted(k for k in {*saved, *identity} if saved.get(k) != identity.get(k))
            if changed:
                raise BenchmarkError(
                    f"{self.folder} is the checkpoint of another {self.kind} (its "
                    f"{', '.join(changed)} differ); delete it to start over"
                )
            return read_ledger(self.folder / LEDGER_FILE)
        if self.folder.exists() and any(self.folder.iterdir()):
            raise BenchmarkError(f"{self.folder} is not a {self.kind} checkpoint")
        self.folder.mkdir(parents=True, exist_ok=True)
        identity_file.write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")
        return ()

    def append(self, entries: Sequence[LedgerEntry]) -> None:
        append_to_ledger(self.folder / LEDGER_FILE, entries)

    def note(self, notes: Sequence[Mapping[str, str]]) -> None:
        """Keep facts about the run beside its records (one JSON object a line)."""
        with (self.folder / NOTES_FILE).open("a", encoding="utf-8") as file:
            file.writelines(json.dumps(n, ensure_ascii=False) + "\n" for n in notes)

    def notes(self) -> tuple[dict[str, str], ...]:
        path = self.folder / NOTES_FILE
        lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
        return tuple(json.loads(line) for line in lines if line.strip())
