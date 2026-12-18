"""Reads past labels via the Numbers app (AppleScript); writes each month as its own formatted file."""
import subprocess
from datetime import datetime
from pathlib import Path

import math

from numbers_parser import RGB, Alignment, Document

from .config import assert_local

HEADER = ["Expenses", "Debited", "Source", "Where", "Date"]


def _run(script: str) -> str:
    try:
        r = subprocess.run(["osascript", "-"], input=script, capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Numbers didn't respond (is a dialog open?)")
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    return r.stdout


def _q(value) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def read_labels(doc: Path, sheets: list[str]) -> list[tuple[str, str]]:
    """(Expenses, Where) pairs from the given sheets only. Missing sheets are ignored."""
    if not doc.exists():
        return []
    script = f'''
    set out to {{}}
    tell application "Numbers"
        set d to open POSIX file {_q(assert_local(doc))}
        repeat with n in {{{", ".join(_q(s) for s in sheets)}}}
            try
                tell table 1 of sheet (n as text) of d
                    set a to value of cells of column 1
                    set b to value of cells of column 4
                end tell
                repeat with i from 2 to count of a
                    set end of out to ((item i of a) as text) & tab & ((item i of b) as text)
                end repeat
            end try
        end repeat
        close d saving no
    end tell
    set AppleScript's text item delimiters to linefeed
    return out as text'''
    pairs = [line.split("\t") for line in _run(script).splitlines()]
    return [(p[0], p[1]) for p in pairs if len(p) == 2 and p[0] and p[0] != "missing value"]


# Look matches the user's sheets: columns A and D bold, Helvetica Neue 24. Colours and order come from settings.
COLUMN_WIDTHS = [151, 394, 404, 198, 198]
FONT, SIZE, LINE_HEIGHT = "Helvetica Neue", 24.0, 34


def _sorted(rows: list[list], order: list[str]) -> list[list]:
    order = order if "*" in order else [*order, "*"]
    rank = lambda w: order.index(w if w in order else "*")
    return sorted(rows, key=lambda r: (rank(r[3]), r[3], r[4]))


def write_month_file(path: Path, name: str, rows: list[list], colours: dict[str, str], order: list[str]):
    """New .numbers file with sheet `name`: a plain table sorted by Where then date, coloured by Where.
    Grouping and totals come from Numbers' Categories (see README); scripts can't create those."""
    path = assert_local(path)
    _close_if_open(path)
    doc = Document(num_header_rows=1, num_header_cols=1, num_rows=1 + len(rows), num_cols=len(HEADER))
    sheet = doc.sheets[0]
    sheet.name = sheet.tables[0].name = name
    table = sheet.tables[0]
    styles = {}

    def style(colour, bold):
        if (colour, bold) not in styles:
            styles[colour, bold] = doc.add_style(
                name=f"{colour or 'plain'}{' bold' if bold else ''}", font_name=FONT, font_size=SIZE, bold=bold,
                text_wrap=True, alignment=Alignment("auto", "top"),
                bg_color=RGB(*bytes.fromhex(colour)) if colour else None)
        return styles[colour, bold]

    def put(r, row, colour, bold_cols):
        for c, value in enumerate(row):
            table.write(r, c, "" if value is None else value, style=style(colour, c in bold_cols))
        lines = max(math.ceil(len(v) * SIZE * 0.62 / (w - 10)) if isinstance(v, str) else 1
                    for v, w in zip(row, COLUMN_WIDTHS))
        table.row_height(r, LINE_HEIGHT * max(lines, 1))

    put(0, HEADER, None, range(len(HEADER)))
    for r, row in enumerate(_sorted(rows, order), start=1):
        put(r, row, colours.get(row[3]), (0, 3))
        table.set_cell_formatting(r, 4, "datetime", date_time_format="d/M/yyyy")
    for c, width in enumerate(COLUMN_WIDTHS):
        table.col_width(c, width)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))


def _close_if_open(path: Path):
    _run(f'''
    tell application "Numbers"
        close (every document whose name is {_q(path.stem)} or name is {_q(path.name)}) saving no
    end tell''')
