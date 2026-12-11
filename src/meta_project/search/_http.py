"""HTTP for the source adapters: retries on transient failures, and polite request spacing."""

import http.client
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping

from meta_project.search._types import SourceError

Fetch = Callable[[str, Mapping[str, str]], bytes]
"""Send `params` to `url` and return the response body. Tests pass a fake."""

RETRIED_STATUSES = (429, 500, 502, 503, 504)


def http_get(url: str, params: Mapping[str, str]) -> bytes:
    return _send(urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}"))


def http_post(url: str, params: Mapping[str, str]) -> bytes:
    return _send(urllib.request.Request(url, data=urllib.parse.urlencode(params).encode()))


class Throttle:
    """Spaces calls at least `min_interval` seconds apart, as each source's usage policy asks."""

    def __init__(self, min_interval: float) -> None:
        self._min_interval = min_interval
        self._last = 0.0

    def wait(self) -> None:
        pause = self._last + self._min_interval - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        self._last = time.monotonic()


def _send(request: urllib.request.Request, attempts: int = 4) -> bytes:
    url = request.full_url.split("?", 1)[0]
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body: bytes = response.read()
                return body
        except urllib.error.HTTPError as error:
            if error.code not in RETRIED_STATUSES or attempt == attempts - 1:
                raise SourceError(f"{url} answered HTTP {error.code}") from error
        except http.client.InvalidURL as error:  # a malformed address, which no retry mends
            raise SourceError(f"{url} is not a valid address: {error}") from error
        except (OSError, http.client.HTTPException) as error:
            # Unreachable (URLError is an OSError), reset, timed out or cut off midway.
            if attempt == attempts - 1:
                reason = error.reason if isinstance(error, urllib.error.URLError) else repr(error)
                raise SourceError(f"{url} unreachable: {reason}") from error
        time.sleep(2**attempt)
    raise AssertionError("unreachable")
