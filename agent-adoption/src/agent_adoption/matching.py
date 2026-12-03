"""Find a ground-truth value in text, tolerant of spacing and number formatting.

Used both to locate facts along the web fetch pipeline (static check) and to
grade answers. Matching is deliberately literal: "16,990원" matches "16990 원"
but not "116,990원", "10W" does not match "10Wh", and nothing is inferred.
Korean words may continue (particles: "USB충전" matches "USB충전식"); digits and
Latin letters may not.
"""

import re
import unicodedata

_SPACES = re.compile(r"\s+")
TOKEN_BREAK = "\u2063"  # INVISIBLE SEPARATOR: not a word character, never in a value
# Whitespace between two digits or two Latin letters separates two tokens.
_TOKEN_GAP = re.compile(r"(?<=\d)\s+(?=\d)|(?<=[a-z])\s+(?=[a-z])")
_THOUSANDS_COMMA = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_MD_IMAGE_OR_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
# One pass, leftmost first: an escaped character is literal ("128\\*188mm"), an asterisk
# between two digits is a times sign ("128*188mm"), any other asterisk run or "~~" is emphasis.
_MD_MARKUP = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|~>])|((?<=\d)\*(?=\d))|\*+|~~")


def normalize(text: str) -> str:
    """Fold width and case, drop whitespace and thousands separators.

    Whitespace between two digits or two Latin letters separates two tokens
    ("…0790\n24,900원", "190ml x 24"), so it becomes TOKEN_BREAK instead of vanishing
    and gluing them into one number or word.
    """
    folded = _THOUSANDS_COMMA.sub("", unicodedata.normalize("NFKC", text).lower())
    return _SPACES.sub("", _TOKEN_GAP.sub(TOKEN_BREAK, folded))


def markdown_to_text(markdown: str) -> str:
    """Strip markdown markup so values split by emphasis or escapes match again."""
    text = _MD_IMAGE_OR_LINK.sub(r" \1 ", markdown)
    return _MD_MARKUP.sub(lambda match: match.group(1) or match.group(2) or "", text)


class TextIndex:
    """A text normalized once, then searched for many values."""

    def __init__(self, text: str) -> None:
        self._normalized = normalize(text)

    def contains(self, value: str) -> bool:
        needle = normalize(value)
        if not needle:
            return False
        pattern = _edge_before(needle[0]) + re.escape(needle) + _edge_after(needle[-1])
        return re.search(pattern, self._normalized) is not None


def _edge_before(first: str) -> str:
    """Digits and Latin letters at the edges must not continue a longer number or word."""
    if first.isdigit():
        return r"(?<![\d.])"
    return r"(?<![a-z])" if _is_latin(first) else ""


def _edge_after(last: str) -> str:
    if last.isdigit():
        return r"(?![\d])(?!\.\d)"
    return r"(?![a-z])" if _is_latin(last) else ""


def _is_latin(character: str) -> bool:
    return "a" <= character <= "z"
