"""Check that a statement is read correctly. Runs locally.

Usage:
    .venv/bin/python tools/check_parse.py idfc|sbi|axis <statement.pdf>          # masked, safe to share
    .venv/bin/python tools/check_parse.py idfc|sbi|axis <statement.pdf> --show   # real values, for your eyes only
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from expenses.parsers import PARSERS  # noqa: E402
from expenses.secrets import open_with_password  # noqa: E402
from pdf_layout import mask  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=PARSERS)
    ap.add_argument("pdf")
    ap.add_argument("--show", action="store_true", help="print real values (do not share)")
    a = ap.parse_args()

    txns = open_with_password(PARSERS[a.kind], a.kind, a.pdf)

    debits = [t for t in txns if t.direction == "debit"]
    credits = [t for t in txns if t.direction == "credit"]
    print(f"rows read: {len(txns)}  (debits {len(debits)}, credits {len(credits)})")
    if txns:
        print(f"date range: {min(t.date for t in txns):%d %b %Y} -> {max(t.date for t in txns):%d %b %Y}")
    m = (lambda s: s) if a.show else mask
    for t in txns:
        amt = f"{t.amount:,.2f}" if a.show else mask(f"{t.amount:,.2f}")
        print(f"{t.date:%d-%m} | {t.direction:6} | {amt:>12} | {m(t.description)[:40]:40} | {t.payment_type} | {t.bank_category}")


if __name__ == "__main__":
    main()
