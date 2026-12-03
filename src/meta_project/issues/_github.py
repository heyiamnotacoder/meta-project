"""`IssueTracker` over the GitHub REST API."""

import json
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

from meta_project.issues._types import Issue, IssueRef

LABEL = "ready-for-human"
PAGE_SIZE = 100
MAX_BODY = 60_000
"""GitHub refuses an issue or comment body over 65,536 characters; keep well under."""

Request = Callable[[str, str, Mapping[str, Any] | None], Any]
"""Send `method` to `url` with an optional JSON body, and return the decoded JSON answer."""


class GitHubIssues:
    """Opens `ready-for-human` issues in `repository` ("owner/name") with `token`
    (in Actions, the workflow token with `issues: write`)."""

    def __init__(self, repository: str, token: str, request: Request | None = None) -> None:
        self._api = f"https://api.github.com/repos/{repository}"
        self._request = request or _http(token)

    def open(self, issue: Issue) -> IssueRef:
        body = _fit(issue.body)
        existing = self._open_with_title(issue.title)
        if existing is not None:
            self._request("POST", f"{self._api}/issues/{existing.number}/comments", {"body": body})
            return existing
        created = self._request(
            "POST",
            f"{self._api}/issues",
            {"title": issue.title, "body": body, "labels": [LABEL]},
        )
        return IssueRef(number=int(created["number"]), url=str(created["html_url"]))

    def _open_with_title(self, title: str) -> IssueRef | None:
        page = 1
        while True:
            listed = self._request(
                "GET",
                f"{self._api}/issues?state=open&labels={LABEL}&per_page={PAGE_SIZE}&page={page}",
                None,
            )
            for item in listed:
                # The issues list also returns pull requests.
                if item["title"] == title and "pull_request" not in item:
                    return IssueRef(number=int(item["number"]), url=str(item["html_url"]))
            if len(listed) < PAGE_SIZE:
                return None
            page += 1


def _fit(body: str) -> str:
    if len(body) <= MAX_BODY:
        return body
    note = "\n\n…cut short: the full text is in the Actions log."
    return body[: MAX_BODY - len(note)] + note


def _http(token: str) -> Request:
    def request(method: str, url: str, body: Mapping[str, Any] | None) -> Any:
        sent = urllib.request.Request(
            url,
            method=method,
            data=None if body is None else json.dumps(body).encode("utf-8"),
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        with urllib.request.urlopen(sent, timeout=30) as response:
            return json.loads(response.read())

    return request
