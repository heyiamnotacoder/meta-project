"""The GitHub issue tracker adapter, over a fake transport."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from meta_project.issues import GitHubIssues, Issue, IssueComment, IssueRef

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
        if method == "GET" and "/comments?" in url:
            number, page = int(url.split("/")[-2]), int(url.rsplit("page=", 1)[1])
            on_issue = [
                {
                    "user": {"login": "maintainer"},
                    "author_association": "OWNER",
                    "body": text,
                    "created_at": "2026-12-04T09:30:00Z",
                    "html_url": f"https://github.com/{REPO}/issues/{number}#c{i}",
                }
                for i, (n, text) in enumerate(self.comments)
                if n == number
            ]
            return on_issue[(page - 1) * 100 : page * 100]
        if method == "PATCH" and url.startswith(f"{API}/issues/"):
            assert body is not None
            self.issues[int(url.split("/")[-1])].update(body)
            return self.issues[int(url.split("/")[-1])]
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


def test_reads_every_comment_on_an_issue_then_closes_it_with_a_comment() -> None:
    github = FakeGitHub()
    tracker = GitHubIssues(REPO, token="t", request=github)
    tracker.open(Issue("Escalation", "Decide"))
    github.comments += [(1, f"note {i}") for i in range(100)] + [(1, "/include")]

    comments = tracker.comments(1)
    tracker.close(1, "Recorded the decision.")

    assert len(comments) == 101, "more than one page"
    assert comments[-1] == IssueComment(
        author="maintainer",
        author_association="OWNER",
        body="/include",
        created_on=date(2026, 12, 4),
        url=f"https://github.com/{REPO}/issues/1#c100",
    )
    assert github.comments[-1] == (1, "Recorded the decision.")
    assert github.issues[1]["state"] == "closed"
