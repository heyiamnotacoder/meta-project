"""What a back-test has screened so far, kept on disk so a stopped run carries on (#22).

A run on a Claude subscription can be stopped by the plan's usage limit (ADR-0020), and one
on an API key by the Spending Cap (ADR-0006). The blind copy lives in memory (ADR-0008), so
without this a stop would lose every screening call already made. The daily search saves
its ledger once per search window, so the checkpoint does too.
"""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.evidence import LedgerEntry, append_to_ledger, read_ledger

IDENTITY_FILE = "back-test.json"
LEDGER_FILE = "screened.jsonl"


class Checkpoint:
    """A folder holding one back-test's screened records and what back-test they belong to:
    its Living Meta-analysis, window, queries, eligibility rule and screening version. A
    run under anything else would mix two back-tests in one report, so it is refused."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def resume(self, identity: Mapping[str, Any]) -> tuple[LedgerEntry, ...]:
        """The records screened so far for the back-test `identity` describes, starting the
        checkpoint if there is none. Never writes into a folder that isn't one."""
        identity_file = self.folder / IDENTITY_FILE
        if identity_file.is_file():
            saved = json.loads(identity_file.read_text(encoding="utf-8"))
            changed = sorted(k for k in {*saved, *identity} if saved.get(k) != identity.get(k))
            if changed:
                raise BenchmarkError(
                    f"{self.folder} is the checkpoint of another back-test (its "
                    f"{', '.join(changed)} differ); delete it to start over"
                )
            return read_ledger(self.folder / LEDGER_FILE)
        if self.folder.exists() and any(self.folder.iterdir()):
            raise BenchmarkError(f"{self.folder} is not a back-test checkpoint")
        self.folder.mkdir(parents=True, exist_ok=True)
        identity_file.write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")
        return ()

    def append(self, entries: Sequence[LedgerEntry]) -> None:
        append_to_ledger(self.folder / LEDGER_FILE, entries)
