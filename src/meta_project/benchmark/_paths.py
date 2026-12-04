"""Where the Benchmark's inputs and schema live. The Benchmark always runs from a checkout of
this repository, so these are not packaged (as with the snapshot schema)."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
