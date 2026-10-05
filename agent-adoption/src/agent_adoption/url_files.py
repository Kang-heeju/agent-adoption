"""Read URL lists: a CSV/TSV export with a `URL` column, or plain text with one URL per line."""

import csv
from pathlib import Path

_URL_HEADER = "url"


def read_urls_file(path: Path) -> list[str]:
    lines = _read_text(path.read_bytes()).splitlines()
    if not lines:
        return []
    dialect = csv.excel_tab if "\t" in lines[0] else csv.excel
    rows = list(csv.reader(lines, dialect))
    header = [cell.strip().lower() for cell in rows[0]]
    if _URL_HEADER in header:
        return _column(rows[1:], header.index(_URL_HEADER))
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def _column(rows: list[list[str]], index: int) -> list[str]:
    cells = (row[index].strip() for row in rows if len(row) > index)
    return [cell for cell in cells if cell]


def _read_text(data: bytes) -> str:
    # utf-8-sig: Google Sheets and Excel's UTF-8 export may start with a BOM.
    # cp949: Korean Excel's default "CSV" export.
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp949")
