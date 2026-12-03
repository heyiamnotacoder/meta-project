"""One normal form for the identifiers a search hit and a Seed study are matched on."""

from collections.abc import Iterable


def identifier_keys(
    pmids: Iterable[str], dois: Iterable[str], registry_ids: Iterable[str]
) -> list[str]:
    """PMIDs as given, DOIs in lower case and registry IDs in upper case, each tagged with its
    kind so that, say, a PMID can never match a registry ID."""
    return [
        *(f"pmid:{i.strip()}" for i in pmids),
        *(f"doi:{i.strip().lower()}" for i in dois),
        *(f"registry:{i.strip().upper()}" for i in registry_ids),
    ]
