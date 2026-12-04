"""How the site names one Included Study, shared by every part of the snapshot."""

from typing import TypedDict


class StudyJson(TypedDict):
    id: str
    label: str
