"""Which hits report something already screened (ADR-0007)."""

from collections.abc import Iterable

from meta_project.search._types import Record, RecordIdentity


class SeenRecords:
    """The identifiers of every record screened so far, to drop hits that repeat one.

    A hit is a duplicate when its ledger key, PMID or DOI has been seen, or when it is a
    Registry Result whose registry ID belongs to a journal article or Registry Result seen
    before and not excluded. A journal article is never dropped for its registry ID alone:
    it may publish a screened Registry Result (and replace it), or be a secondary analysis
    (an Escalation).
    """

    def __init__(self, identities: Iterable[RecordIdentity] = ()) -> None:
        self._keys: set[str] = set()
        self._pmids: set[str] = set()
        self._dois: set[str] = set()
        self._trials: set[str] = set()
        for identity in identities:
            self.add(identity)

    def add(self, identity: RecordIdentity) -> None:
        self._keys.add(identity.key)
        if identity.pmid:
            self._pmids.add(identity.pmid)
        if identity.doi:
            self._dois.add(normalise_doi(identity.doi))
        if identity.kind != "preprint" and not identity.excluded:
            self._trials.update(identity.registry_ids)

    def copy(self) -> "SeenRecords":
        seen = SeenRecords()
        seen._keys, seen._pmids = set(self._keys), set(self._pmids)
        seen._dois, seen._trials = set(self._dois), set(self._trials)
        return seen

    def has_seen(self, record: Record) -> bool:
        return (
            record.id in self._keys
            or (record.pmid is not None and record.pmid in self._pmids)
            or (record.doi is not None and normalise_doi(record.doi) in self._dois)
            or (
                record.kind == "registry_result"
                and any(i in self._trials for i in record.registry_ids)
            )
        )


def normalise_doi(doi: str) -> str:
    """DOIs are case-insensitive, and some sources give them as a doi.org link."""
    doi = doi.strip().lower()
    for prefix in (
        "https://doi.org/",
        "http://doi.org/",
        "https://dx.doi.org/",
        "http://dx.doi.org/",
        "doi:",
    ):
        doi = doi.removeprefix(prefix)
    return doi
