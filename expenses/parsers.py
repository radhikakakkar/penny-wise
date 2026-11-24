"""Statement PDF readers. Each returns a list of Txn, all processed locally."""
import logging
import re
from dataclasses import dataclass
from datetime import datetime

import pdfplumber

logging.getLogger("pdfminer").setLevel(logging.ERROR)  # hide harmless Axis font warnings


@dataclass
class Txn:
    source: str          # IDFC | Cc-SBI | Cc-Axis
    date: datetime
    description: str
    amount: float
    direction: str       # debit | credit
    bank_category: str = ""   # IDFC only
    payment_type: str = ""    # IDFC only


def _amount(s: str) -> float:
    return float(re.sub(r"[^\d.]", "", s))


def _open(path, password):
    return pdfplumber.open(path, password=password or "")


# SBI card line: "16 Nov 26 UPI-SHOP NAME 27.00 D"
SBI_LINE = re.compile(r"^(\d{2} [A-Z][a-z]{2} \d{2}) (.+?) ([\d,]+\.\d{2}) ([CD])$")


def parse_sbi(path, password=None):
    out = []
    with _open(path, password) as pdf:
        for page in pdf.pages:
            for line in (page.extract_text() or "").splitlines():
                m = SBI_LINE.match(line.strip())
                if not m:
                    continue
                d, desc, amt, dc = m.groups()
                out.append(Txn("Cc-SBI", datetime.strptime(d, "%d %b %y"), desc.strip(),
                               _amount(amt), "credit" if dc == "C" else "debit"))
    return out


# Axis card line: "29 Sep '26 MERCHANT,CITY ₹ 999.00 Debit"
AXIS_LINE = re.compile(r"^(\d{2} [A-Z][a-z]{2} '\d{2}) (.+?) \W? ?([\d,]+\.\d{2}) (Debit|Credit)$")


def parse_axis(path, password=None):
    out = []
    with _open(path, password) as pdf:
        for page in pdf.pages:
            for line in (page.extract_text() or "").splitlines():
                m = AXIS_LINE.match(line.strip())
                if not m:
                    continue
                d, desc, amt, dc = m.groups()
                out.append(Txn("Cc-Axis", datetime.strptime(d, "%d %b '%y"), desc.strip(),
                               _amount(amt), dc.lower()))
    return out


# IDFC columns: Date | Payment Type | Transaction Name | Category | Amount (names can wrap to a 2nd line)
IDFC_DATE = re.compile(r"^\d{2} [A-Z][a-z]{2}, \d{4}$")
AMOUNT_TOKEN = re.compile(r"^\W?[\d,]+\.\d{2}$")  # "₹1,234.00"
IDFC_HEADERS = ["Date", "Payment", "Transaction", "Category", "Amount"]


def _lines(words, tol=3):
    """Group words into visual lines by their vertical position."""
    lines = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if lines and abs(lines[-1][0]["top"] - w["top"]) <= tol:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(l, key=lambda w: w["x0"]) for l in lines]


def parse_idfc(path, password=None):
    out, cur = [], None

    def flush():
        if cur:
            amt_txt = " ".join(cur["amount"])
            out.append(Txn(
                "IDFC",
                datetime.strptime(" ".join(cur["date"]), "%d %b, %Y"),
                " ".join(cur["name"]).strip(),
                _amount(amt_txt),
                "credit" if "+" in amt_txt else "debit",
                " ".join(cur["category"]).strip(),
                " ".join(cur["ptype"]).strip(),
            ))

    with _open(path, password) as pdf:
        for page in pdf.pages:
            cols = None
            for line in _lines(page.extract_words()):
                texts = [w["text"] for w in line]
                if all(h in texts for h in IDFC_HEADERS):
                    xs = {w["text"]: w["x0"] for w in line}
                    cols = [("ptype", xs["Payment"] - 2), ("name", xs["Transaction"] - 2),
                            ("category", xs["Category"] - 2)]
                    continue
                if cols is None or texts[0] == "Page":
                    continue
                starts_txn = len(texts) >= 3 and IDFC_DATE.match(" ".join(texts[:3]))
                if starts_txn:
                    flush()
                    cur = {"date": texts[:3], "ptype": [], "name": [], "category": [], "amount": []}
                    line = line[3:]
                elif cur is None:
                    continue
                for w in line:
                    t = w["text"]
                    if t == "+" or AMOUNT_TOKEN.match(t):
                        cur["amount"].append(t)
                        continue
                    col = "ptype"
                    for name, edge in cols:
                        if w["x0"] >= edge:
                            col = name
                    cur[col].append(t)
        flush()
    return out


PARSERS = {"idfc": parse_idfc, "sbi": parse_sbi, "axis": parse_axis}
