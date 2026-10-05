"""Read URL lists: a CSV/TSV export with a `URL` column, or plain text with one URL per line."""

import csv
from pathlib import Path

_URL_HEADER = "url"


def read_urls_file(path: Path) -> list[str]:
    # utf-8-sig: spreadsheet exports (Excel, Google Sheets) often start with a BOM.
    lines = path.read_text(encoding="utf-8-sig").splitlines()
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
