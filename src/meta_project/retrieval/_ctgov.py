"""ClinicalTrials.gov posted results, over the API v2 (public domain data)."""

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

from meta_project.evidence import ScreenedRecord
from meta_project.retrieval._types import SourceText

API = "https://clinicaltrials.gov/api/v2/studies"

Fetch = Callable[[str], bytes | None]
"""GET `url` and return the body, or None when the server has no such study (HTTP 404)."""


class RetrievalError(RuntimeError):
    """A source failed or answered with something we cannot read."""


class ClinicalTrialsGovResults:
    """The results posted for any of the record's registry ids, preferred over the abstract
    because they give arm-level counts directly."""

    def __init__(self, fetch: Fetch | None = None) -> None:
        self._fetch = fetch or _http_get

    def find(self, record: ScreenedRecord) -> SourceText | None:
        for nct in record.registry_ids:
            if not nct.startswith("NCT"):
                continue
            body = self._fetch(f"{API}/{nct}")
            if body is None:
                continue
            try:
                study = json.loads(body)
            except json.JSONDecodeError as error:
                raise RetrievalError(f"ClinicalTrials.gov sent invalid JSON for {nct}") from error
            if study.get("hasResults"):
                return SourceText("registry_results", nct, render_results(nct, study))
        return None


def render_results(nct: str, study: Mapping[str, Any]) -> str:
    """The parts of a study's posted results that extraction needs, as compact JSON."""
    title = study.get("protocolSection", {}).get("identificationModule", {}).get("briefTitle", "")
    results = study.get("resultsSection", {})
    keep = (
        *("type", "title", "description", "populationDescription", "timeFrame"),
        *("paramType", "unitOfMeasure", "groups", "denoms", "classes"),
    )
    measures = [
        {key: measure[key] for key in keep if key in measure}
        for measure in results.get("outcomeMeasuresModule", {}).get("outcomeMeasures", [])
    ]
    adverse = results.get("adverseEventsModule", {})
    groups = [
        {key: value for key, value in group.items() if key != "description"}
        for group in adverse.get("eventGroups", [])
    ]
    return "\n\n".join(
        [
            f"ClinicalTrials.gov posted results for {nct}: {title}",
            "Outcome measures:\n" + json.dumps(measures, ensure_ascii=False),
            "Participants with adverse events, by group:\n"
            + json.dumps(groups, ensure_ascii=False),
        ]
    )


def _http_get(url: str, attempts: int = 4) -> bytes | None:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body: bytes = response.read()
                return body
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            if error.code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                raise RetrievalError(f"{url} answered HTTP {error.code}") from error
        except urllib.error.URLError as error:
            if attempt == attempts - 1:
                raise RetrievalError(f"{url} unreachable: {error.reason}") from error
        time.sleep(2**attempt)
    raise AssertionError("unreachable")
