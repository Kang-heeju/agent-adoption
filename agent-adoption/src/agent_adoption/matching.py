"""Find a ground-truth value in text, tolerant of spacing and number formatting.

Used both to locate facts along the web fetch pipeline (static check) and to
grade answers. Matching is deliberately literal: "16,990원" matches "16990 원"
but not "116,990원", and nothing is inferred.
"""

import re
import unicodedata

_SPACES = re.compile(r"\s+")
_THOUSANDS_COMMA = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_MD_IMAGE_OR_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_MD_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|~>])")
_MD_EMPHASIS = re.compile(r"\*+|~~")


def normalize(text: str) -> str:
    """Fold width and case, drop whitespace and thousands separators."""
    folded = unicodedata.normalize("NFKC", text).lower()
    return _SPACES.sub("", _THOUSANDS_COMMA.sub("", folded))


def markdown_to_text(markdown: str) -> str:
    """Strip markdown markup so values split by emphasis or escapes match again."""
    text = _MD_IMAGE_OR_LINK.sub(r" \1 ", markdown)
    text = _MD_ESCAPE.sub(r"\1", text)
    return _MD_EMPHASIS.sub("", text)


class TextIndex:
    """A text normalized once, then searched for many values."""

    def __init__(self, text: str) -> None:
        self._normalized = normalize(text)

    def contains(self, value: str) -> bool:
        needle = normalize(value)
        if not needle:
            return False
        # Digits at the edges must not continue into a longer number.
        before = r"(?<![\d.])" if needle[0].isdigit() else ""
        after = r"(?![\d])(?!\.\d)" if needle[-1].isdigit() else ""
        return re.search(before + re.escape(needle) + after, self._normalized) is not None
