"""Print the LAYOUT of a bank/card statement PDF with all personal data masked.

Every letter becomes 'a'/'A' and every digit becomes '9', EXCEPT common
statement words (Date, Amount, Debit, UPI, ...) which are kept so the column
structure is readable. Safe to paste the output into a chat.

Usage:
    .venv/bin/python tools/pdf_layout.py <statement.pdf> [--pages 2] [--lines 40]
The password (if any) is asked interactively and never stored or printed.
"""
import argparse
import getpass
import re
import sys

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect

KEEP = {
    # column / section headers commonly found in Indian bank & card statements
    "date", "txn", "tran", "transaction", "transactions", "value", "posting",
    "narration", "description", "particulars", "details", "remarks", "merchant",
    "amount", "amt", "debit", "debits", "credit", "credits", "withdrawal",
    "withdrawals", "deposit", "deposits", "balance", "closing", "opening",
    "dr", "cr", "inr", "rs", "ref", "reference", "no", "number", "chq",
    "cheque", "mode", "type", "category", "points", "reward", "rewards",
    "total", "statement", "summary", "period", "from", "to", "page", "of",
    "upi", "imps", "neft", "rtgs", "nach", "ach", "pos", "atm", "emi",
    "card", "account", "a/c", "payment", "payments", "due", "minimum",
    "limit", "available", "spends", "purchases", "fee", "fees", "charges",
    "gst", "igst", "cgst", "sgst", "tax", "interest", "cashback", "refund",
    "reversal", "paid", "received", "sent", "status", "time", "id",
    "utr", "rrn", "via", "on", "at", "by", "for", "the", "and", "in",
}


def mask_token(tok: str) -> str:
    if tok.strip(".:,()-/").lower() in KEEP:
        return tok
    tok = re.sub(r"[A-Z]", "A", tok)
    tok = re.sub(r"[a-z]", "a", tok)
    return re.sub(r"\d", "9", tok)


def mask(text) -> str:
    if text is None:
        return ""
    return " ".join(mask_token(t) for t in str(text).split())


def open_pdf(path):
    try:
        return pdfplumber.open(path)
    except PDFPasswordIncorrect:
        pass
    except Exception as e:  # some encrypted PDFs raise other pdfminer errors
        if "password" not in str(e).lower() and "encrypt" not in str(e).lower():
            raise
    pw = getpass.getpass(f"Password for {path} (not stored): ")
    return pdfplumber.open(path, password=pw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--pages", type=int, default=2, help="pages to inspect")
    ap.add_argument("--lines", type=int, default=40, help="text lines per page")
    a = ap.parse_args()

    with open_pdf(a.pdf) as pdf:
        print(f"# pages: {len(pdf.pages)}")
        for i, page in enumerate(pdf.pages[: a.pages], 1):
            text = page.extract_text() or ""
            print(f"\n===== PAGE {i}: text ({'none - maybe scanned' if not text.strip() else 'ok'}) =====")
            for line in text.splitlines()[: a.lines]:
                print(mask(line))
            tables = page.extract_tables()
            print(f"\n===== PAGE {i}: {len(tables)} table(s) detected =====")
            for t_i, table in enumerate(tables, 1):
                print(f"-- table {t_i}: {len(table)} rows x {len(table[0]) if table else 0} cols")
                for row in table[:6]:
                    print(" | ".join(mask(c) for c in row))


if __name__ == "__main__":
    try:
        main()
    except PDFPasswordIncorrect:
        sys.exit("Wrong password.")
