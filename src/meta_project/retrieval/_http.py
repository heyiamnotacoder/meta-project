"""HTTP GET for every retrieval source, with retries, and errors that say whether to wait."""

import http.client
import time
import urllib.error
import urllib.request
from collections.abc import Callable

Fetch = Callable[[str], bytes | None]
"""GET `url` and return the body, or None when the server has no such thing (HTTP 404
or 410). Raises `RefusedError` when the server won't give it to us, and `RetrievalError`
when the source is down."""


class RetrievalError(RuntimeError):
    """A source failed or answered with something we cannot read. The record waits for the
    next run rather than settling for a poorer source."""


class RefusedError(RetrievalError):
    """The server answered but won't serve this, such as HTTP 403 or a file too large.
    Asking again tomorrow won't help, so the next source is tried instead."""


_RETRY = (429, 500, 502, 503, 504)


def http_get(
    url: str,
    accept: str = "application/json",
    max_bytes: int | None = None,
    attempts: int = 4,
) -> bytes | None:
    try:
        request = urllib.request.Request(url, headers={"Accept": accept})
    except ValueError as error:  # a malformed link, which no retry will mend
        raise RefusedError(f"not a URL we can fetch: {url!r}") from error
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body: bytes = response.read() if max_bytes is None else response.read(max_bytes + 1)
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                return None
            if error.code not in _RETRY:
                raise RefusedError(f"{url} answered HTTP {error.code}") from error
            if attempt == attempts - 1:
                raise RetrievalError(f"{url} answered HTTP {error.code}") from error
        except http.client.InvalidURL as error:
            raise RefusedError(f"not a URL we can fetch: {url!r}") from error
        # Unreachable, timed out, or cut off while reading (a reset connection, a short
        # body): all worth another try, and then the source is down.
        except (OSError, http.client.HTTPException) as error:
            if attempt == attempts - 1:
                raise RetrievalError(f"{url} unreachable: {error}") from error
        else:
            if max_bytes is not None and len(body) > max_bytes:
                raise RefusedError(f"{url} is larger than {max_bytes} bytes")
            return body
        time.sleep(2**attempt)
    raise AssertionError("unreachable")
