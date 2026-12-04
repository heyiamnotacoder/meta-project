"""Two runs fired close together never overlap (spec #1; ADR-0001, ADR-0006)."""

from pathlib import Path
from typing import Any

import yaml

WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"


def _can_push(workflow: dict[str, Any]) -> bool:
    granted = [workflow.get("permissions") or {}]
    granted += [job.get("permissions") or {} for job in workflow.get("jobs", {}).values()]
    return any(isinstance(p, dict) and p.get("contents") == "write" for p in granted) or any(
        p == "write-all" for p in granted
    )


def test_every_workflow_that_can_push_waits_for_the_one_before_it() -> None:
    pushing = []
    for path in sorted(WORKFLOWS.glob("*.y*ml")):
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        if _can_push(workflow):
            pushing.append(path.name)
            assert workflow.get("concurrency") == {
                "group": "evidence-store",
                "cancel-in-progress": False,
            }, f"{path.name} can push but doesn't wait for other runs"
    assert "daily-update.yml" in pushing
