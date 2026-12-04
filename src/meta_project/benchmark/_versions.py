"""The Pipeline Version as every Benchmark report records it."""

from typing import TypedDict

from meta_project.screening import PipelineVersion


class PipelineVersionJson(TypedDict):
    label: str
    promptSet: str
    triageModel: str
    eligibilityModel: str


def pipeline_version_json(version: PipelineVersion) -> PipelineVersionJson:
    return {
        "label": version.label,
        "promptSet": version.prompt_set,
        "triageModel": version.triage_model,
        "eligibilityModel": version.eligibility_model,
    }
