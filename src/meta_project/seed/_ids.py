"""Ids made from a Seed's own labels."""

import re


def slug(label: str) -> str:
    """Lower case, every run of other characters one "-": `Beck USA 2014` is
    `beck-usa-2014`, `Dupilumab_600mg_300mg_q2w` is `dupilumab-600mg-300mg-q2w`."""
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
