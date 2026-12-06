"""A registry of named Prompt Sets for one pipeline stage, and the lock on the released ones."""

import hashlib
import importlib
import json
import pkgutil
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from meta_project.llm import LlmRequest

LOCK_FILE = "lock.json"
"""The lock file's name, in the package that holds a stage's Prompt Sets."""


class PromptSetLike(Protocol):
    """What the registry needs of a stage's Prompt Set."""

    @property
    def id(self) -> str: ...

    def fingerprint(self) -> str: ...


class UnknownPromptSet(KeyError):
    """No Prompt Set of that stage has this id."""


def fingerprint(prompt_set_id: str, requests: Iterable[LlmRequest]) -> str:
    """A hash of everything a Prompt Set sends the models: its id and the requests it makes
    for a stage's fixed specimen inputs (model, effort, system text, prompt, output schema
    and token limit). Two sets with the same fingerprint send the same calls."""
    payload = {
        "id": prompt_set_id,
        "requests": [
            {
                "model": r.model,
                "effort": r.effort,
                "system": r.system,
                "prompt": r.prompt,
                "output_schema": r.output_schema,
                "max_tokens": r.max_tokens,
            }
            for r in requests
        ],
    }
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class PromptRegistry[T: PromptSetLike]:
    """Every named Prompt Set of one stage, which one is live, and which are locked.

    A locked (released) set may never change: changing one means adding a new set. The
    live set must be locked, so every decision the daily run makes names a set that can
    still be read as it was."""

    sets: Mapping[str, T]
    locked: Mapping[str, str]
    """Released set id -> its fingerprint when it was locked."""
    live: T

    def get(self, prompt_set_id: str) -> T:
        try:
            return self.sets[prompt_set_id]
        except KeyError:
            known = ", ".join(sorted(self.sets))
            raise UnknownPromptSet(f"No Prompt Set {prompt_set_id!r} (known: {known})") from None

    def is_locked(self, prompt_set: T) -> bool:
        """Whether `prompt_set` is a released set exactly as it was locked."""
        return self.locked.get(prompt_set.id) == prompt_set.fingerprint()

    def problems(self) -> tuple[str, ...]:
        """Every way the registry breaks the lock: a locked set changed or gone, or a live
        set that isn't locked. Empty when all is well."""
        found: list[str] = []
        for prompt_set_id, locked in sorted(self.locked.items()):
            current = self.sets.get(prompt_set_id)
            if current is None:
                found.append(f"{prompt_set_id} is locked but no longer exists.")
            elif (now := current.fingerprint()) != locked:
                found.append(
                    f"{prompt_set_id} is locked but has changed (locked {locked}, now {now}). "
                    "A released Prompt Set can't change: add a new one instead."
                )
        if self.live.id not in self.locked:
            found.append(f"The live set {self.live.id} is not locked.")
        return tuple(found)


def load_registry[T: PromptSetLike](package: str, kind: type[T], live: str) -> PromptRegistry[T]:
    """Load every Prompt Set in `package`, one module each, and its lock file.

    Each module defines `PROMPT_SET`, a `kind`, whose id is the module's name with
    hyphens for underscores (`screening_2.py` holds "screening-2"), so a new set is a new
    file and nothing else."""
    root = importlib.import_module(package)
    sets: dict[str, T] = {}
    for module in pkgutil.iter_modules(root.__path__):
        loaded = importlib.import_module(f"{package}.{module.name}")
        prompt_set = getattr(loaded, "PROMPT_SET", None)
        if not isinstance(prompt_set, kind):
            raise TypeError(f"{loaded.__name__} must define PROMPT_SET, a {kind.__name__}")
        if prompt_set.id != module.name.replace("_", "-"):
            raise ValueError(
                f"{loaded.__name__} holds {prompt_set.id!r}: a set's file is named for its id"
            )
        sets[prompt_set.id] = prompt_set
    lock_path = Path(next(iter(root.__path__))) / LOCK_FILE
    locked = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else {}
    if live not in sets:
        raise UnknownPromptSet(f"The live set {live!r} is not in {package}")
    return PromptRegistry(sets=sets, locked=locked, live=sets[live])
