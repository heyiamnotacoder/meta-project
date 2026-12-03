"""The GitHub issue tracker adapter, over a fake transport."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from meta_project.issues import GitHubIssues, Issue, IssueRef

REPO = "owner/repo"
API = f"https://api.github.com/repos/{REPO}"


@dataclass
class FakeGitHub:
    """Open issues by number, answering the few REST calls the adapter makes."""

    issues: dict[int, dict[str, Any]] = field(default_factory=dict)
    comments: list[tuple[int, str]] = field(default_factory=list)

    def __call__(self, method: str, url: str, body: Mapping[str, Any] | None) -> Any:
        if method == "GET" and url.startswith(f"{API}/issues?"):
            page = int(url.rsplit("page=", 1)[1])
            listed = [i for i in self.issues.values() if "ready-for-human" in i["labels"]]
            return [
                {**i, "labels": [{"name": n} for n in i["labels"]]}
                for i in listed[(page - 1) * 100 : page * 100]
            ]
        if method == "POST" and url == f"{API}/issues":
            assert body is not None
            number = len(self.issues) + 1
            self.issues[number] = {
                "number": number,
                "title": body["title"],
                "labels": list(body["labels"]),
                "html_url": f"https://github.com/{REPO}/issues/{number}",
            }
            return self.issues[number]
        if method == "POST" and url.endswith("/comments"):
            assert body is not None
            number = int(url.split("/")[-2])
            self.comments.append((number, body["body"]))
            return {"id": len(self.comments)}
        raise AssertionError(f"unexpected call {method} {url}")


def test_an_issue_already_open_gets_a_comment_instead_of_a_second_issue() -> None:
    github = FakeGitHub()
    tracker = GitHubIssues(REPO, token="t", request=github)

    first = tracker.open(Issue("Daily run failed", "PubMed answered 503"))
    again = tracker.open(Issue("Daily run failed", "PubMed answered 503 again"))
    other = tracker.open(Issue("LLM spending cap reached for 2026-12", "Spent $49.90"))

    assert first == again == IssueRef(1, f"https://github.com/{REPO}/issues/1")
    assert other.number == 2
    assert github.issues[1]["labels"] == ["ready-for-human"]
    assert github.comments == [(1, "PubMed answered 503 again")]
