"""ClinicalTrials.gov adapter over API v2: studies with posted results, by last update date."""

import json
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from meta_project.search._http import Fetch, Throttle, http_get
from meta_project.search._types import Record, SearchWindow, SourceError

STUDIES_URL = "https://clinicaltrials.gov/api/v2/studies"
PAGE_SIZE = 1000
"""The most API v2 returns per page."""
MAX_PAGES = 10
FETCH_BATCH = 100
"""NCT ids looked up in one request (`filter.ids`, in the URL)."""
FIELDS = (
    "NCTId",
    "BriefTitle",
    "OfficialTitle",
    "BriefSummary",
    "LastUpdatePostDate",
    "Condition",
    "InterventionName",
    "StudyType",
    "DesignAllocation",
    "Phase",
    "HasResults",
)


class ClinicalTrialsGovSource:
    """Searches ClinicalTrials.gov for studies with posted results, by last update post date.

    Only studies with results are asked for: an entry without results has nothing to pool.
    Posting results updates the entry, so a trial is found when its results appear. Every
    hit is a Registry Result (ADR-0007). The query is API v2's `query.term` (Essie syntax).
    """

    def __init__(self, fetch: Fetch | None = None, min_interval: float = 1.2) -> None:
        self._fetch = fetch or http_get
        # The API allows about 50 requests a minute.
        self._throttle = Throttle(min_interval)

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        params = {
            "query.term": query,
            "filter.advanced": (
                f"AREA[LastUpdatePostDate]RANGE[{window.start.isoformat()},"
                f"{window.end.isoformat()}]"
            ),
            "aggFilters": "results:with",
        }
        return self._all_studies(params, f"in {window.start}..{window.end}")

    def fetch(self, native_ids: Sequence[str]) -> list[Record]:
        """The Registry Results with these NCT ids, `FETCH_BATCH` at a time. A study whose
        results were taken down is left out."""
        records: list[Record] = []
        for start in range(0, len(native_ids), FETCH_BATCH):
            batch = native_ids[start : start + FETCH_BATCH]
            records.extend(self._all_studies({"filter.ids": ",".join(batch)}, "for a batch"))
        return records

    def _all_studies(self, search: Mapping[str, str], where: str) -> list[Record]:
        params = {
            **search,
            "fields": ",".join(FIELDS),
            "pageSize": str(PAGE_SIZE),
            "format": "json",
        }
        records: list[Record] = []
        token: str | None = None
        for _ in range(MAX_PAGES):
            page = self._page(params if token is None else {**params, "pageToken": token})
            try:
                studies = page["studies"]
                records.extend(parse_study(s) for s in studies if s.get("hasResults") is True)
                token = page.get("nextPageToken")
            except (KeyError, TypeError, ValueError) as error:
                raise SourceError(
                    f"ClinicalTrials.gov returned an unreadable page: {error!r}"
                ) from error
            if not token:
                return records
        raise SourceError(
            f"ClinicalTrials.gov found more than {MAX_PAGES * PAGE_SIZE} studies {where}; "
            "check the query"
        )

    def _page(self, params: Mapping[str, str]) -> dict[str, Any]:
        self._throttle.wait()
        try:
            page = json.loads(self._fetch(STUDIES_URL, params))
        except ValueError as error:
            raise SourceError(f"ClinicalTrials.gov returned invalid JSON: {error}") from error
        if not isinstance(page, dict):
            raise SourceError("ClinicalTrials.gov returned an unreadable page")
        return page


def parse_study(study: Mapping[str, Any]) -> Record:
    """One API v2 study with posted results as a Registry Result `Record`."""
    protocol = study["protocolSection"]
    identification = protocol["identificationModule"]
    nct_id = str(identification["nctId"])
    design = protocol.get("designModule", {})
    lines = [protocol.get("descriptionModule", {}).get("briefSummary", "").strip()]
    if conditions := protocol.get("conditionsModule", {}).get("conditions"):
        lines.append(f"Conditions: {'; '.join(conditions)}")
    interventions = protocol.get("armsInterventionsModule", {}).get("interventions", [])
    if names := [str(i["name"]) for i in interventions if i.get("name")]:
        lines.append(f"Interventions: {'; '.join(names)}")
    lines.append(f"Design: {_design(design)}")
    return Record(
        source="clinicaltrials.gov",
        native_id=nct_id,
        title=str(identification.get("officialTitle") or identification["briefTitle"]),
        abstract="\n".join(line for line in lines if line),
        entry_date=date.fromisoformat(protocol["statusModule"]["lastUpdatePostDateStruct"]["date"]),
        registry_ids=(nct_id,),
        kind="registry_result",
    )


def _design(design: Mapping[str, Any]) -> str:
    parts = [str(design.get("studyType", "unknown type")).lower()]
    if allocation := design.get("designInfo", {}).get("allocation"):
        parts.append(str(allocation).lower().replace("_", " "))
    parts.extend(_phase(p) for p in design.get("phases", []))
    return ", ".join(parts)


def _phase(phase: object) -> str:
    """`PHASE3` -> `phase 3`, `EARLY_PHASE1` -> `early phase 1`, `NA` -> `phase n/a`."""
    text = str(phase).lower().replace("_", " ")
    return "phase n/a" if text == "na" else text.replace("phase", "phase ").replace("  ", " ")
