"""Escalation files: one YAML file per Escalation under `escalations/` (ADR-0009).

A file is written when the Escalation is raised, and rewritten when its issue is opened
and when the Maintainer's decision is recorded, so each step's diff reads as one change.
"""

from datetime import date
from pathlib import Path
from typing import Any, cast

import yaml

from meta_project.evidence._types import (
    ESCALATION_TRIGGERS,
    HUMAN_DECISIONS,
    ArmCount,
    ArmData,
    ArmMean,
    Escalation,
    EscalationTrigger,
    EvidenceError,
    HumanDecision,
    OutcomeMismatch,
    Resolution,
)

ESCALATIONS_DIR = "escalations"


def read_escalations(folder: Path) -> tuple[Escalation, ...]:
    escalations = []
    for path in sorted(folder.glob("*.yaml")):
        try:
            escalation = _parse(yaml.safe_load(path.read_text(encoding="utf-8")))
        except (KeyError, TypeError, ValueError) as error:
            raise EvidenceError(f"{path}: malformed Escalation ({error!r})") from error
        if path.stem != escalation.id:
            raise EvidenceError(f"{path}: file name does not match its id {escalation.id!r}")
        escalations.append(escalation)
    return tuple(escalations)


def add_escalations(folder: Path, escalations: tuple[Escalation, ...]) -> None:
    """Write newly raised Escalations. One already raised is an error, never a duplicate."""
    for escalation in escalations:
        if (folder / f"{escalation.id}.yaml").exists():
            raise EvidenceError(f"{folder}: Escalation {escalation.id} was already raised")
    for escalation in escalations:
        _write(folder, escalation)


def update_escalation(folder: Path, escalation: Escalation) -> None:
    """Rewrite an Escalation already raised, such as when its issue is opened or resolved."""
    if not (folder / f"{escalation.id}.yaml").is_file():
        raise EvidenceError(f"{folder}: no Escalation {escalation.id} to update")
    _write(folder, escalation)


def _write(folder: Path, escalation: Escalation) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(_serialise(escalation), sort_keys=False, allow_unicode=True, width=88)
    (folder / f"{escalation.id}.yaml").write_text(text, encoding="utf-8")


def _serialise(escalation: Escalation) -> dict[str, Any]:
    resolution = escalation.resolution
    data: dict[str, Any] = {
        "trigger": escalation.trigger,
        "subject": escalation.subject,
        "subject_title": escalation.subject_title,
        "raised_on": escalation.raised_on.isoformat(),
        "evidence_seen": escalation.evidence_seen,
    }
    if escalation.mismatches:
        data["mismatches"] = [
            {
                "outcome": m.outcome,
                "reported_as": m.reported_as,
                "why": m.why,
                "arms": [_serialise_arm(a) for a in m.arms],
                **({} if m.note is None else {"note": m.note}),
            }
            for m in escalation.mismatches
        ]
    if escalation.map_targets:
        data["map_targets"] = list(escalation.map_targets)
    data["issue"] = escalation.issue
    data["resolution"] = (
        None
        if resolution is None
        else {
            "decision": resolution.decision,
            **({} if resolution.target is None else {"target": resolution.target}),
            "decided_by": resolution.decided_by,
            "decided_on": resolution.decided_on.isoformat(),
            "source": resolution.source,
            "recorded_on": resolution.recorded_on.isoformat(),
        }
    )
    return data


def _parse(data: dict[str, Any]) -> Escalation:
    resolution = data["resolution"]
    issue = data["issue"]
    return Escalation(
        trigger=cast(EscalationTrigger, _one_of(data["trigger"], ESCALATION_TRIGGERS)),
        subject=str(data["subject"]),
        subject_title=str(data["subject_title"]),
        raised_on=_date(data["raised_on"]),
        evidence_seen=str(data["evidence_seen"]),
        mismatches=tuple(_mismatch(m) for m in data.get("mismatches") or ()),
        map_targets=tuple(str(t) for t in data.get("map_targets") or ()),
        issue=None if issue is None else int(issue),
        resolution=None
        if resolution is None
        else Resolution(
            decision=cast(HumanDecision, _one_of(resolution["decision"], HUMAN_DECISIONS)),
            target=None if resolution.get("target") is None else str(resolution["target"]),
            decided_by=str(resolution["decided_by"]),
            decided_on=_date(resolution["decided_on"]),
            source=str(resolution["source"]),
            recorded_on=_date(resolution["recorded_on"]),
        ),
    )


def _mismatch(data: dict[str, Any]) -> OutcomeMismatch:
    return OutcomeMismatch(
        outcome=str(data["outcome"]),
        reported_as=str(data["reported_as"]),
        why=str(data["why"]),
        arms=_parse_arms(data["arms"]),
        note=None if data.get("note") is None else str(data["note"]),
    )


def _serialise_arm(arm: ArmCount | ArmMean) -> dict[str, Any]:
    if isinstance(arm, ArmCount):
        return {"treatment": arm.treatment, "events": arm.events, "total": arm.total}
    return {"treatment": arm.treatment, "mean": arm.mean, "sd": arm.sd, "total": arm.total}


def _parse_arms(arms: list[dict[str, Any]]) -> ArmData:
    """Counts, or means for a continuous Outcome's mismatch (#48)."""
    if arms and all("mean" in a for a in arms):
        return tuple(
            ArmMean(str(a["treatment"]), float(a["mean"]), float(a["sd"]), int(a["total"]))
            for a in arms
        )
    return tuple(
        ArmCount(treatment=str(a["treatment"]), events=int(a["events"]), total=int(a["total"]))
        for a in arms
    )


def _date(value: object) -> date:
    # Hand-edited YAML may hold an unquoted date, which the parser already made a date.
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def _one_of(value: object, allowed: tuple[str, ...]) -> str:
    if value not in allowed:
        raise ValueError(f"expected one of {allowed}, got {value!r}")
    return str(value)
