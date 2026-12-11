"""The source adapters' HTTP: a transient failure is tried again, a lasting one is a
SourceError the daily run can wait out."""

import http.client
import time
import urllib.request

import pytest

from meta_project.search import SourceError
from meta_project.search._http import http_post


class _Response:
    def __init__(self, answers: list[bytes | Exception]) -> None:
        self._answers = answers

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def read(self) -> bytes:
        answer = self._answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def _answering(monkeypatch: pytest.MonkeyPatch, answers: list[bytes | Exception]) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", lambda *_, **__: _Response(answers))
    monkeypatch.setattr(time, "sleep", lambda _: None)


def test_a_body_cut_off_midway_is_asked_for_again(monkeypatch: pytest.MonkeyPatch) -> None:
    _answering(monkeypatch, [http.client.IncompleteRead(b"<PubmedArticleSet>"), b"<ok/>"])

    assert http_post("https://eutils.example/efetch.fcgi", {"id": "1"}) == b"<ok/>"


def test_a_connection_that_keeps_dropping_is_a_source_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _answering(monkeypatch, [ConnectionResetError("reset by peer")] * 4)

    with pytest.raises(SourceError, match=r"efetch\.fcgi"):
        http_post("https://eutils.example/efetch.fcgi", {"id": "1"})
