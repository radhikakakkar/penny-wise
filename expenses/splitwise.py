"""Splitwise expenses: statements/<month>/splitwise.csv with columns date, expense, amount, where.
`amount` is your share. Settle-up payments don't go here; they are skipped on the bank side."""
import csv
from collections import Counter
from datetime import datetime
from pathlib import Path

from .review import Row, row_id

SOURCE = "Splitwise"


def read_splitwise(folder: Path, month: str) -> list[Row]:
    path = folder / "splitwise.csv"
    if not path.exists():
        return []
    rows, seen = [], Counter()
    with path.open(newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            date = datetime.strptime(r["date"].strip(), "%Y-%m-%d")
            if f"{date:%Y-%m}" != month:
                continue
            expense, where, amount = r["expense"].strip(), r["where"].strip(), float(r["amount"].replace(",", ""))
            key = (SOURCE, date, amount, expense.lower())
            seen[key] += 1
            rows.append(Row(row_id(*key, seen[key]), f"{date:%Y-%m-%d}", SOURCE, expense, amount, "debit",
                            expense, where, "splitwise", f"{expense} | {where}"))
    return rows
