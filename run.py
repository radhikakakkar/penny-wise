"""Month-end commands.  build: statements + Shortcut log -> review.csv   write: review.csv -> sheet"""
import argparse
from collections import Counter
from datetime import datetime

from expenses import config
from expenses.labeller import Labeller, clean_payee, load_memory, load_rules, payee_key, save_memory
from expenses.matcher import match
from expenses.numbers_io import read_labels, write_month_file
from expenses.parsers import PARSERS, Txn
from expenses.review import Row, keep_your_fixes, parse_date, read_review, row_id, write_review, you_saved_it
from expenses.secrets import open_with_password
from expenses.settings import load_settings
from expenses.shortcut_log import read_log
from expenses.splitwise import read_splitwise


def sheet_name(month: str) -> str:
    return datetime.strptime(month, "%Y-%m").strftime("%B %Y")


def previous_sheets(month: str, n: int = 2) -> list[str]:
    y, m = map(int, month.split("-"))
    out = []
    for _ in range(n):
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
        out.append(datetime(y, m, 1).strftime("%B %Y"))
    return out


def read_statements(month: str) -> list[Txn]:
    txns = []
    for pdf in sorted(config.statements_dir(month).glob("*.pdf")):
        kind = next((k for k in PARSERS if k in pdf.name.lower()), None)
        if not kind:
            print(f"  ! skipped {pdf.name}: name must contain idfc, sbi or axis")
            continue
        found = open_with_password(PARSERS[kind], kind, pdf)
        in_month = [t for t in found if f"{t.date:%Y-%m}" == month]
        print(f"  {pdf.name}: {len(in_month)} of {len(found)} rows are in {month}")
        txns += in_month
    return txns


def build(month: str):
    txns = read_statements(month)
    entries = read_log(config.SHORTCUT_LOG, month)
    print(f"  Shortcut log: {len(entries)} entries")
    try:
        history = read_labels(config.EXPENSES, previous_sheets(month))
    except Exception as e:
        print(f"  ! could not read past sheets ({e}); continuing without them")
        history = []

    pairs, leftovers = match(txns, entries)
    items = [(t, pairs.get(i), "") for i, t in enumerate(txns)]
    items += [(Txn(e.source, e.date, e.payee, e.amount, e.direction), e, "not in statement yet") for e in leftovers]

    s = load_settings()
    if s.shortcut_outdated():
        print("  ! Shortcut categories/purposes changed: run tools/make_shortcut.py and reinstall on your iPhone")
    labeller = Labeller(load_rules(config.RULES), load_memory(config.MEMORY), history,
                        (s.auto_min, s.auto_max), s.misc_max)
    seen, rows = Counter(), []
    for t, entry, note in items:
        expense, where, label_from = labeller.label(t, entry)
        key = (t.source, t.date, t.amount, payee_key(t.description))
        seen[key] += 1
        rows.append(Row(row_id(*key, seen[key]), f"{t.date:%Y-%m-%d}", t.source, clean_payee(t.description),
                        t.amount, t.direction, expense, where, label_from, f"{expense} | {where}", note))
    splitwise = read_splitwise(config.statements_dir(month), month)
    print(f"  Splitwise: {len(splitwise)} rows")
    rows += splitwise

    path = config.review_path(month)
    rows = keep_your_fixes(rows, read_review(path), you_saved_it(path))
    write_review(path, rows)
    print(f"\nDraft: {path}")
    for source, n in Counter(r.label_from for r in rows).most_common():
        print(f"  {source:9} {n}")
    todo = sum(r.label_from in ("guess", "unsure") for r in rows)
    next_cmd = f".venv/bin/python run.py write --month {month}"
    print(f"{todo} row(s) to review (guess / unsure). Save with Cmd+S, then run:\n  {next_cmd}" if todo
          else f"Nothing to review. Next:\n  {next_cmd}")


def write(month: str):
    rows = read_review(config.review_path(month))
    if not rows:
        raise SystemExit("No review.csv for this month - run build first.")
    keep = [r for r in rows if r.where.upper() != "SKIP"]

    def as_sheet_row(r):
        where = r.where or ("Credits" if r.type == "credit" else "")
        return [r.expense, r.amount, "" if r.card == "IDFC" else r.card, where, parse_date(r.date)]

    name = sheet_name(month)
    path = config.review_path(month).with_name(f"{name}.numbers")
    s = load_settings()
    write_month_file(path, name, [as_sheet_row(r) for r in keep], s.colours, s.group_order)

    memory = load_memory(config.MEMORY)
    for r in keep:
        if r.type == "debit" and (r.label_from == "shortcut" or f"{r.expense} | {r.where}" != r.suggested):
            memory[r.payee.lower()] = [r.expense, r.where]
    save_memory(config.MEMORY, memory)
    print(f"Created sheet: {name}  ({len(keep)} rows)\n  {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["build", "write"])
    ap.add_argument("--month", required=True, help="YYYY-MM, e.g. 2026-11")
    a = ap.parse_args()
    {"build": build, "write": write}[a.command](a.month)
