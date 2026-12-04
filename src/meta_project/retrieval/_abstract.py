"""The PubMed abstract: the last resort, when nothing fuller is available."""

from meta_project.evidence import ScreenedRecord
from meta_project.retrieval._types import SourceText
from meta_project.search import PubMedSource


class PubMedAbstracts:
    """Fetches the record's title and abstract again: the ledger keeps ids, not abstracts
    (ADR-0005)."""

    def __init__(self, pubmed: PubMedSource) -> None:
        self._pubmed = pubmed

    def find(self, record: ScreenedRecord) -> SourceText | None:
        if record.pmid is None:
            return None
        found = self._pubmed.fetch([record.pmid])
        if not found or not found[0].abstract:
            return None
        article = found[0]
        return SourceText(
            "abstract",
            f"pubmed:{article.pmid}",
            f"Title: {article.title}\n\nAbstract: {article.abstract}",
        )
