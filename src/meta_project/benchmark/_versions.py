"""The Pipeline Version as every Benchmark report records it."""

from typing import TypedDict

from meta_project.pipeline import PipelineVersion


class PipelineVersionJson(TypedDict):
    label: str
    screeningPromptSet: str
    triageModel: str
    eligibilityModel: str
    extractionPromptSet: str
    extractionModel: str


def pipeline_version_json(version: PipelineVersion) -> PipelineVersionJson:
    return {
        "label": version.label,
        "screeningPromptSet": version.screening.prompt_set,
        "triageModel": version.screening.triage_model,
        "eligibilityModel": version.screening.eligibility_model,
        "extractionPromptSet": version.extraction.prompt_set,
        "extractionModel": version.extraction.model,
    }
