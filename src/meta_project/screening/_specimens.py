"""The specimen inputs a screening Prompt Set's fingerprint is taken on (ADR-0023).

Changing them changes every set's fingerprint and fails the lock test: change them only
with a deliberate re-lock, in the same pull request, saying why."""

from datetime import date

from meta_project.search import Record

SPECIMEN_RULE = "Randomised controlled trials of any drug for the specimen condition."
SPECIMEN_RECORDS = (
    Record(
        source="pubmed",
        native_id="1",
        title="A specimen trial",
        abstract="Participants were randomised to drug or placebo.",
        entry_date=date(2026, 1, 1),
        pmid="1",
        doi="10.0000/specimen",
        registry_ids=("NCT00000001",),
    ),
    Record(
        source="clinicaltrials",
        native_id="NCT00000002",
        title="A specimen registry entry",
        abstract="",
        entry_date=date(2026, 1, 1),
        registry_ids=("NCT00000002",),
        kind="registry_result",
    ),
)
"""Fixed records that between them show every part of a screening request."""
