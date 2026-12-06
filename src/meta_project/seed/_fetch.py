"""Fetching the Seed source files we may not redistribute from their publisher (ADR-0018).

The repository keeps each such folder's `SHA256SUMS` and the publisher's file manifest, but
not the files. `fetch_seed_sources` downloads the missing ones into the same place (a
git-ignored path) and accepts only the exact bytes the audit hashed.
"""

import hashlib
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

Download = Callable[[str], bytes]
"""Return the body at `url`. Tests pass a fake."""


class SeedSourcesError(Exception):
    """Seed source files are missing, or a download differs from the audited file."""


@dataclass(frozen=True)
class RemoteCopy:
    """Where a Seed folder's uncommitted files come from."""

    manifest: str
    """The publisher's file list in the folder (JSON lines with `path` and `download`)."""
    under: str
    """The folder's subfolder that holds the fetched files, e.g. `osf/`. Manifest paths are
    relative to it; `SHA256SUMS` paths are relative to the Seed folder."""

    def __post_init__(self) -> None:
        if not self.under.endswith("/"):
            raise ValueError(f"RemoteCopy.under must end with '/': {self.under!r}")


def require_seed_sources(folder: Path, remote: RemoteCopy) -> None:
    """Raise unless every fetched file `SHA256SUMS` lists is present."""
    missing = [path for path in _expected(folder, remote) if not (folder / path).is_file()]
    if missing:
        raise SeedSourcesError(
            f"{len(missing)} Seed source files are missing from {folder} (first: {missing[0]}). "
            "They are not in the repository (ADR-0018): run "
            "`meta-project seed-fetch <living-meta-analysis>` first."
        )


def fetch_seed_sources(
    folder: Path, remote: RemoteCopy, download: Download, workers: int = 4
) -> tuple[str, ...]:
    """Download every listed file that is missing or changed, checking each against
    `SHA256SUMS`. Returns the paths fetched. A mismatching download is not written."""
    urls = _manifest_urls(folder / remote.manifest)
    wanted = {
        path: expected
        for path, expected in _expected(folder, remote).items()
        if not ((folder / path).is_file() and _sha256((folder / path).read_bytes()) == expected)
    }
    for path in wanted:
        if path.removeprefix(remote.under) not in urls:
            raise SeedSourcesError(f"{path} is not in {remote.manifest}")

    def fetch(path: str) -> str:
        body = download(urls[path.removeprefix(remote.under)])
        if _sha256(body) != wanted[path]:
            raise SeedSourcesError(
                f"{path}: the download differs from the audited file (SHA-256 mismatch); "
                "the publisher may have replaced it."
            )
        _write_atomically(folder / path, body)
        return path

    # Downloads are independent and each waits on a redirect, so a few run at once; more
    # than that and OSF answers 429 to shared CI runners.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return tuple(pool.map(fetch, wanted))


RETRIED_STATUSES = (429, 500, 502, 503, 504)
"""Transient answers worth retrying, as the search adapters do; others fail at once."""


def http_download(url: str, attempts: int = 6) -> bytes:
    for attempt in range(attempts):
        wait = 2.0**attempt
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                body: bytes = response.read()
                return body
        except urllib.error.HTTPError as error:
            if error.code not in RETRIED_STATUSES or attempt == attempts - 1:
                raise SeedSourcesError(f"{url} answered HTTP {error.code}") from error
            wait = max(wait, _retry_after(error.headers.get("Retry-After")))
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt == attempts - 1:
                raise SeedSourcesError(f"{url} unreachable: {error}") from error
        time.sleep(min(wait, 60.0))
    raise AssertionError("unreachable")


def _retry_after(header: str | None) -> float:
    """Seconds to wait from a Retry-After header given in seconds; 0 if absent or a date."""
    try:
        return float(header) if header else 0.0
    except ValueError:
        return 0.0


def _expected(folder: Path, remote: RemoteCopy) -> dict[str, str]:
    """`SHA256SUMS` entries under `remote.under`: path -> SHA-256."""
    expected = {}
    for line in (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, path = line.split("  ", 1)
        if path.startswith(remote.under):
            expected[path] = digest
    return expected


def _manifest_urls(manifest: Path) -> dict[str, str]:
    urls = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entry = json.loads(line)
            urls[str(entry["path"])] = str(entry["download"])
    return urls


def _sha256(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def _write_atomically(target: Path, body: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".fetch-")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(body)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
