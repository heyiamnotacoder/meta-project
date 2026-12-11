"""The protocol's extraction rule (#100): which data each Outcome takes (time point,
analysis set, instruments, how arms map to Treatments), read from the Living
Meta-analysis's definition and sent to the extraction model, as the eligibility rule is
sent to screening (ADR-0029)."""

from dataclasses import replace
from pathlib import Path

from meta_project import extraction
from meta_project.evidence import EvidenceStore, LivingMetaAnalysisDefinition
from meta_project.extraction._specimens import SPECIMEN_DEFINITIONS

DEFINITION = """\
id: rules
title: Extraction rule test
condition: Test condition
framework: frequentist
model:
  effects: random
reference_treatment: placebo
treatments:
  - {id: placebo, name: Placebo}
outcomes:
  - {id: response, name: Response, kind: binary, effect_measure: OR, better: higher}
"""


def _definition(root: Path, text: str) -> LivingMetaAnalysisDefinition:
    folder = root / "rules"
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(text, encoding="utf-8")
    return EvidenceStore(root).load("rules").definition


def test_a_definition_keeps_its_protocols_extraction_rule(tmp_path: Path) -> None:
    text = DEFINITION + "extraction_rule: >\n  Time point: week 12.\n  Analysis: ITT.\n"

    assert _definition(tmp_path, text).extraction_rule == "Time point: week 12. Analysis: ITT."
    assert _definition(tmp_path / "none", DEFINITION).extraction_rule is None


def test_both_pilots_extract_by_their_protocols_rule() -> None:
    store = EvidenceStore(Path("evidence"))
    for lma in ("systemic-ad", "topical-ad"):
        rule = store.load(lma).definition.extraction_rule
        assert rule is not None and rule.startswith(
            f"The protocol's rules (docs/prospero/{lma}.md)"
        )


def test_the_model_reads_the_rule_and_takes_its_time_point_from_it() -> None:
    rule = "Time point: the visit closest to week 12, within 1 to 16 weeks."
    definition = replace(SPECIMEN_DEFINITIONS[0], extraction_rule=rule)

    system = extraction.PROMPT_SETS.get("extraction-11").system(definition)

    assert rule in system
    assert "primary timepoint of the Outcome as the trial defines it" not in system


def test_without_a_rule_the_model_is_told_the_trials_primary_time_point() -> None:
    system = extraction.PROMPT_SETS.get("extraction-11").system(SPECIMEN_DEFINITIONS[1])

    assert "The protocol's rules" not in system
    assert "the trial's primary time point" in system


def test_each_pilots_rule_is_the_text_of_its_prospero_draft() -> None:
    """The model reads the protocol, word for word: the rule after its opening sentence
    is the draft's data extraction field."""
    store = EvidenceStore(Path("evidence"))
    for lma in ("systemic-ad", "topical-ad"):
        rule = store.load(lma).definition.extraction_rule
        assert rule is not None
        _, body = rule.split(" for the data each Outcome takes. ", 1)
        draft = Path(f"docs/prospero/{lma}.md").read_text(encoding="utf-8")
        field = draft.split("### Data extraction from published articles and reports", 1)[1]
        quoted = " ".join(
            line.removeprefix("> ") for line in field.splitlines() if line.startswith("> ")
        ).split(" ---")[0]
        assert " ".join(body.split()) in " ".join(quoted.split())
