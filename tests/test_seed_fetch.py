"""Seed source files we may not redistribute are fetched from their publisher, not
committed (ADR-0018). The fetch must give exactly the bytes we audited, or nothing."""

import hashlib
import json
from pathlib import Path

import pytest

from meta_project.seed import RemoteCopy, SeedSourcesError, fetch_seed_sources, require_seed_sources

REMOTE = RemoteCopy(manifest="manifest.jsonl", under="osf/")


def folder_with(tmp_path: Path, files: dict[str, bytes]) -> Path:
    """A Seed folder whose SHA256SUMS and manifest list `files` (path under `osf/`)."""
    folder = tmp_path / "seed"
    folder.mkdir()
    (folder / "SHA256SUMS").write_text(
        "".join(f"{hashlib.sha256(body).hexdigest()}  osf/{path}\n" for path, body in files.items())
        + f"{hashlib.sha256(b'kept').hexdigest()}  SOURCE.md\n"
    )
    (folder / "manifest.jsonl").write_text(
        "".join(
            json.dumps({"path": path, "download": f"https://osf.example/{path}"}) + "\n"
            for path in [*files, "a result image we did not keep.png"]
        )
    )
    return folder


def test_fetch_downloads_each_missing_file_and_skips_those_already_present(tmp_path: Path) -> None:
    files = {"Data/IGA bin.xlsx": b"workbook one", "Results/SoF.xlsx": b"workbook two"}
    folder = folder_with(tmp_path, files)
    (folder / "osf" / "Results").mkdir(parents=True)
    (folder / "osf" / "Results" / "SoF.xlsx").write_bytes(b"workbook two")
    asked: list[str] = []

    def download(url: str) -> bytes:
        asked.append(url)
        return files[url.removeprefix("https://osf.example/")]

    fetched = fetch_seed_sources(folder, REMOTE, download)

    assert fetched == ("osf/Data/IGA bin.xlsx",)
    assert asked == ["https://osf.example/Data/IGA bin.xlsx"]
    assert (folder / "osf" / "Data" / "IGA bin.xlsx").read_bytes() == b"workbook one"
    require_seed_sources(folder, REMOTE)  # nothing missing now


def test_a_download_that_differs_from_the_audited_file_is_refused_and_not_written(
    tmp_path: Path,
) -> None:
    folder = folder_with(tmp_path, {"Data/IGA bin.xlsx": b"workbook one"})

    with pytest.raises(SeedSourcesError, match=r"IGA bin\.xlsx"):
        fetch_seed_sources(folder, REMOTE, lambda url: b"changed upstream")

    assert not (folder / "osf" / "Data" / "IGA bin.xlsx").exists()


def test_reading_a_seed_whose_files_were_not_fetched_says_how_to_fetch_them(
    tmp_path: Path,
) -> None:
    folder = folder_with(tmp_path, {"Data/IGA bin.xlsx": b"workbook one"})

    with pytest.raises(SeedSourcesError, match="seed-fetch"):
        require_seed_sources(folder, REMOTE)


def test_a_failed_download_stops_the_ones_not_yet_started(tmp_path: Path) -> None:
    """A rate-limited publisher should not be asked for every remaining file."""
    folder = folder_with(tmp_path, {"a.xlsx": b"one", "b.xlsx": b"two", "c.xlsx": b"three"})
    asked: list[str] = []

    def download(url: str) -> bytes:
        asked.append(url)
        raise SeedSourcesError(f"{url} answered HTTP 429")

    with pytest.raises(SeedSourcesError, match="429"):
        fetch_seed_sources(folder, REMOTE, download, workers=1)

    assert asked == ["https://osf.example/a.xlsx"]
