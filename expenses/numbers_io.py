"""Reads past labels via the Numbers app (AppleScript); writes each month as its own formatted file."""
import subprocess
from datetime import datetime
from pathlib import Path

import math

from numbers_parser import RGB, Alignment, Document

from .config import assert_local

HEADER = ["Expenses", "Debited", "Source", "Where", "Date"]


def _run(script: str) -> str:
    r = subprocess.run(["osascript", "-"], input=script, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    return r.stdout


def _q(value) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def read_labels(doc: Path, sheets: list[str]) -> list[tuple[str, str]]:
    """(Expenses, Where) pairs from the given sheets only. Missing sheets are ignored."""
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


# Matches the October 2026 sheet: row colour by category, columns A and D bold, Helvetica Neue 24.
COLOURS = {
    "Here & There": "ab6ce3", "Mutual Fund": "56c1ff", "Shopping": "fff056", "Bills": "16e7cf",
    "Salary": "929292", "Rent": "ee220c", "Flights": "f27200",
    "FD": "1db100", "For Ri": "ff42a1", "Credits": "b8e6b8",
}
COLUMN_WIDTHS = [151, 394, 404, 198, 198]
FONT, SIZE, LINE_HEIGHT = "Helvetica Neue", 24.0, 34


GROUP_COLOUR = "d6d6d6"
GROUP_ORDER = ["Shopping", "Here & There", "Bills", "Rent", "Flights", "For Ri", "*",
               "Mutual Fund", "FD", "Salary", "Credits"]  # "*" = any other category


def _group(rows: list[list]) -> list[tuple[str, list[list]]]:
    groups = {}
    for row in rows:
        groups.setdefault(row[3], []).append(row)
    rank = lambda w: GROUP_ORDER.index(w if w in GROUP_ORDER else "*")
    return [(w, sorted(groups[w], key=lambda r: r[4])) for w in sorted(groups, key=rank)]


def write_month_file(path: Path, name: str, rows: list[list]):
    """New .numbers file with sheet `name`: rows grouped by Where under a grey header with a live total."""
    path = assert_local(path)
    _close_if_open(path)
    groups = _group(rows)
    doc = Document(num_header_rows=1, num_header_cols=1, num_rows=1 + len(rows) + len(groups), num_cols=len(HEADER))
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
    totals, r = [], 1
    for where, members in groups:
        total = sum(row[1] or 0 for row in members)  # fixed number; replaced by a live formula below
        put(r, [where, total, None, None, None], GROUP_COLOUR, (0, 1))
        totals.append((r + 1, r + 2, r + 1 + len(members)))  # 1-based rows for the formula
        for row in members:
            r += 1
            put(r, row, COLOURS.get(where), (0, 3))
            table.set_cell_formatting(r, 4, "datetime", date_time_format="d/M/yyyy")
        r += 1
    for c, width in enumerate(COLUMN_WIDTHS):
        table.col_width(c, width)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    _add_totals(path, totals)
    live = sum(bool(Document(str(path)).sheets[0].tables[0].cell(h - 1, 1).formula) for h, _, _ in totals)
    if live < len(totals):
        print("  ! totals are fixed numbers, not live formulas (close the file in Numbers and run write again)")


def _close_if_open(path: Path):
    _run(f'''
    tell application "Numbers"
        close (every document whose name is {_q(path.stem)} or name is {_q(path.name)}) saving no
    end tell''')


def _add_totals(path: Path, totals: list[tuple[int, int, int]]):
    """Live =SUM formulas in each group header (numbers-parser can't write formulas, Numbers can)."""
    sets = "\n".join(f'set value of cell 2 of row {h} to "=SUM(B{a}:B{b})"' for h, a, b in totals)
    _run(f'''
    tell application "Numbers"
        set d to open POSIX file {_q(path)}
        tell table 1 of sheet 1 of d
            {sets}
        end tell
        save d
        close d
    end tell''')
