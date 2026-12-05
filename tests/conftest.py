"""Tests that read the topical Seed's OSF workbooks are skipped when the workbooks have
not been fetched: they are not in the repository (ADR-0017). CI fetches them first."""

from pathlib import Path

import pytest

from meta_project.seed import RemoteCopy, SeedSourcesError, require_seed_sources

COCHRANE = Path(__file__).resolve().parent.parent / "seed-sources" / "cochrane-lax-2024"


def _workbooks_missing() -> bool:
    try:
        require_seed_sources(COCHRANE, RemoteCopy("osf-file-manifest.jsonl", "osf/"))
    except SeedSourcesError:
        return True
    return False


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "seed_workbooks: reads the topical Seed's OSF workbooks (fetched, ADR-0017)"
    )


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    marked = [item for item in items if item.get_closest_marker("seed_workbooks")]
    if marked and _workbooks_missing():
        skip = pytest.mark.skip(
            reason="OSF workbooks not fetched: run `uv run meta-project seed-fetch topical-ad`"
        )
        for item in marked:
            item.add_marker(skip)
