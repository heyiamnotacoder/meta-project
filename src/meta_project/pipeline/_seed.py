"""Loading a Seed's data into the evidence store, for the Maintainer to check and sign off."""

from collections import defaultdict
from pathlib import Path

from meta_project.evidence import EvidenceError, EvidenceStore
from meta_project.seed import SeedLoad, load_seed


def load_seed_into(
    store: EvidenceStore, living_meta_analysis_id: str, seed_sources: Path
) -> SeedLoad:
    """Write every study the Seed's data yields. A study file the load would not write is
    never deleted here: the load stops and names it, for the Maintainer to look at."""
    state = store.load(living_meta_analysis_id)
    loaded = load_seed(state.definition, seed_sources)
    stale = {s.id for s in state.studies} - {s.id for s in loaded.studies}
    if stale:
        raise EvidenceError(
            f"{living_meta_analysis_id}: study files not in the Seed's data: {sorted(stale)}"
        )
    for study in loaded.studies:
        store.write_study(living_meta_analysis_id, study)
    return loaded


def set_aside_report(loaded: SeedLoad) -> str:
    """What the load did not use, by Outcome, as Markdown for the Maintainer's check."""
    by_outcome = defaultdict(list)
    for item in loaded.set_aside:
        by_outcome[item.outcome].append(item)
    lines = [
        f"# Seed data set aside\n\n{len(loaded.studies)} studies loaded; "
        f"{len(loaded.set_aside)} study Outcomes set aside.\n"
    ]
    for outcome, items in sorted(by_outcome.items()):
        lines.append(f"\n## {outcome}\n")
        lines.extend(
            f"- **{i.study}** (rows {', '.join(map(str, i.source.rows))}): {i.reason}"
            for i in items
        )
    return "\n".join(lines) + "\n"
