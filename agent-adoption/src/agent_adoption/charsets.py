"""Decode an HTML body the way browsers pick its encoding.

Order: byte order mark, then the HTTP header charset, then a `<meta>` declaration,
then UTF-8. A declared charset that Python cannot use for text (unknown names,
`idna`, `rot13`) is skipped instead of breaking the fetch.
"""

import codecs
import re
from collections.abc import Iterator

DEFAULT_ENCODING = "utf-8"
_SNIFF_BYTES = 4096
_META_CHARSET = re.compile(
    rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_\-.:]+)""", re.IGNORECASE
)
# EUC-KR pages routinely contain CP949-only characters; CP949 is the safe superset.
_KOREAN_LEGACY = "cp949"
_ALIASES = {"euc-kr": _KOREAN_LEGACY, "euc_kr": _KOREAN_LEGACY, "ks_c_5601-1987": _KOREAN_LEGACY}
_BOMS = (
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)


def decode_html(body: bytes, header_charset: str | None) -> tuple[str, str]:
    """Return the decoded text and the encoding used. Undecodable bytes become U+FFFD."""
    encoding = next(
        (name for name in _declared(body, header_charset) if _is_text_encoding(name)),
        DEFAULT_ENCODING,
    )
    return body.decode(encoding, errors="replace"), encoding


def _declared(body: bytes, header_charset: str | None) -> Iterator[str]:
    for bom, name in _BOMS:
        if body.startswith(bom):
            yield name
    if header_charset:
        yield _ALIASES.get(header_charset.lower(), header_charset)
    match = _META_CHARSET.search(body[:_SNIFF_BYTES])
    if match:
        name = match.group(1).decode("ascii")
        yield _ALIASES.get(name.lower(), name)


def _is_text_encoding(name: str) -> bool:
    # Must be non-empty: CPython decodes b"" without even looking the codec up.
    try:
        b"<".decode(name, errors="replace")
    except (LookupError, UnicodeError):
        return False
    return True


def decode_text(body: bytes, header_charset: str | None) -> str:
    """Decode a plain text file (robots.txt, llms.txt). Undecodable bytes become U+FFFD.

    Text files carry no <meta> charset, and Korean sites still serve EUC-KR files
    without declaring it, so undeclared bodies try UTF-8 first and then CP949.
    """
    boms = [name for bom, name in _BOMS if body.startswith(bom)]
    header = [_ALIASES.get(header_charset.lower(), header_charset)] if header_charset else []
    for name in (*boms, *header, DEFAULT_ENCODING, _KOREAN_LEGACY):
        if not _is_text_encoding(name):
            continue
        try:
            return body.decode(name).removeprefix("\ufeff")
        except UnicodeDecodeError:
            continue
    return body.decode(DEFAULT_ENCODING, errors="replace").removeprefix("\ufeff")
