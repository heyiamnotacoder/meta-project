"""The protocol's extraction rule (#100): which data each Outcome takes (time point,
analysis set, instruments, how arms map to Treatments), read from the Living
Meta-analysis's definition and sent to the extraction model, as the eligibility rule is
sent to screening (ADR-0029)."""

from dataclasses import replace
from pathlib import Path

from meta_project import extraction
from meta_project.evidence import EvidenceStore, LivingMetaAnalysisDefinition
from meta_project.extraction._specimens import SPECIMEN_DEFINITIONS
from meta_project.extraction.prompt_sets import extraction_12

REPO = Path(__file__).resolve().parent.parent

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


def test_the_model_reads_the_rule_and_takes_its_time_point_from_it() -> None:
    rule = "Time point: the visit closest to week 12, within 1 to 16 weeks."
    definition = replace(SPECIMEN_DEFINITIONS[0], extraction_rule=rule)

    system = extraction.PROMPT_SETS.get("extraction-11").system(definition)

    assert rule in system
    assert "primary timepoint of the Outcome as the trial defines it" not in system


def test_without_a_rule_the_model_gets_extraction_10s_text() -> None:
    for definition in SPECIMEN_DEFINITIONS:
        bare = replace(definition, extraction_rule=None)
        assert extraction.PROMPT_SETS.get("extraction-11").system(
            bare
        ) == extraction.PROMPT_SETS.get("extraction-10").system(bare)


def test_each_pilots_rule_is_the_text_of_its_prospero_draft() -> None:
    """The model reads the protocol, word for word: each pilot's rule is its opening
    sentence, naming the draft, then the draft's data extraction field."""
    store = EvidenceStore(REPO / "evidence")
    for lma in ("systemic-ad", "topical-ad"):
        rule = store.load(lma).definition.extraction_rule
        opening = f"The protocol's rules (docs/prospero/{lma}.md) for the data each Outcome takes. "
        assert rule is not None and rule.startswith(opening)
        draft = (REPO / "docs" / "prospero" / f"{lma}.md").read_text(encoding="utf-8")
        field = draft.split("### Data extraction from published articles and reports", 1)[1]
        field = field.split("\n---", 1)[0]
        quoted = " ".join(
            line.removeprefix(">").strip() for line in field.splitlines() if line.startswith(">")
        )
        assert " ".join(quoted.split()) == " ".join(rule.removeprefix(opening).split())


def test_extraction_12_holds_only_a_measure_that_differs_and_reads_none_as_zero() -> None:
    """extraction-12 is extraction-11 plus two sentences, word for word otherwise."""
    for definition in (
        SPECIMEN_DEFINITIONS[0],
        replace(SPECIMEN_DEFINITIONS[0], extraction_rule=None),
    ):
        new = extraction.PROMPT_SETS.get("extraction-12").system(definition)
        old = extraction.PROMPT_SETS.get("extraction-11").system(definition)

        assert new.count(extraction_12.ZERO_EVENTS) == 1
        assert new.count(extraction_12.HOLD_ONLY_A_DIFFERING_MEASURE) == 1
        assert (
            new.replace(extraction_12.ZERO_EVENTS, "").replace(
                extraction_12.HOLD_ONLY_A_DIFFERING_MEASURE, ""
            )
            == old
        )


def test_extraction_13_extracts_what_the_rules_settle() -> None:
    """extraction-13 is extraction-12 plus three sentences, word for word otherwise."""
    from meta_project.extraction.prompt_sets import extraction_13

    added = (
        extraction_13.RULES_CHOOSE_THE_VISIT,
        extraction_13.ANY_LISTED_EVENT,
        extraction_13.NONE_OVER_A_LONGER_PERIOD,
    )
    for definition in (
        SPECIMEN_DEFINITIONS[0],
        replace(SPECIMEN_DEFINITIONS[0], extraction_rule=None),
    ):
        new = extraction.PROMPT_SETS.get("extraction-13").system(definition)
        old = extraction.PROMPT_SETS.get("extraction-12").system(definition)

        for sentence in added:
            assert new.count(sentence) == 1
            new = new.replace(sentence, "")
        assert new == old
