"""The guard on an Update Note's prose: it may state no number that the facts don't."""

import re
from decimal import Decimal

_DIGITS = re.compile(r"\d+(?:\.\d+)?")
_WORDS = {
    word: Decimal(value)
    for value, words in enumerate(
        [
            ("zero",),
            ("one", "once", "first"),
            ("two", "twice", "second", "both"),
            ("three", "third"),
            ("four", "fourth"),
            ("five", "fifth"),
            ("six", "sixth"),
            ("seven", "seventh"),
            ("eight", "eighth"),
            ("nine", "ninth"),
            ("ten", "tenth"),
            ("eleven", "eleventh"),
            ("twelve", "twelfth"),
        ]
    )
    for word in words
}
_WORD = re.compile(r"\b(" + "|".join(sorted(_WORDS, key=len, reverse=True)) + r")\b", re.I)


def numbers_in(text: str) -> frozenset[Decimal]:
    """Every number `text` states, in digits or in words, compared by value (1.50 == 1.5)."""
    found = {Decimal(match) for match in _DIGITS.findall(text)}
    found |= {_WORDS[match.lower()] for match in _WORD.findall(text)}
    return frozenset(found)


def states_only(prose: str, facts: str) -> bool:
    """True when every number `prose` states also appears in `facts`."""
    return numbers_in(prose) <= numbers_in(facts)
