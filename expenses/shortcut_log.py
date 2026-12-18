"""Reads the Shortcut log: one line per SMS -> `time <tab> purpose | category <tab> SMS`."""
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

AMT = r"(?P<amt>[\d,]+(?:\.\d+)?)"
DATE_DMY = r"(?P<date>\d{2}/\d{2}/\d{2})"
DATE_DASH = r"(?P<date>\d{2}-\d{2}-\d{2})"
SMS_PATTERNS = [  # (source, direction, pattern, date format); credit SMS carry no payee
    ("IDFC", "debit", rf"debited by Rs\.? ?{AMT} on {DATE_DMY}; (?P<payee>.+?) credited", "%d/%m/%y"),
    ("IDFC", "credit", rf"credited with INR {AMT} on {DATE_DMY}", "%d/%m/%y"),
    ("Cc-SBI", "debit", rf"Rs\.? ?{AMT} spent on your SBI Credit Card .*? at (?P<payee>.+?) on {DATE_DASH}", "%d-%m-%y"),
    ("Cc-Axis", "debit", rf"Spent INR {AMT} Axis Bank Card no\. \S+ {DATE_DASH} [\d:]+ IST (?P<payee>.+?) Avl Limit", "%d-%m-%y"),
]
SMS_PATTERNS = [(src, d, re.compile(p, re.I), fmt) for src, d, p, fmt in SMS_PATTERNS]


@dataclass
class LogEntry:
    logged_at: datetime
    source: str
    date: datetime
    payee: str
    amount: float
    expense: str = ""
    where: str = ""
    direction: str = "debit"

    @property
    def skipped(self) -> bool:
        return not self.expense


def parse_sms(sms: str):
    """(source, date, payee, amount, direction) or None."""
    sms = " ".join(sms.split())
    for source, direction, pattern, fmt in SMS_PATTERNS:
        if m := pattern.search(sms):
            payee = " ".join((m.groupdict().get("payee") or "").split())
            return source, datetime.strptime(m["date"], fmt), payee, float(m["amt"].replace(",", "")), direction
    return None


def read_log(path: Path, month: str) -> list[LogEntry]:
    if not path.exists():
        return []
    entries, unreadable = [], 0
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        parsed = parse_sms(parts[2]) if len(parts) == 3 else None
        if not parsed:
            unreadable += bool(line.strip())
            continue
        label = parts[1].strip()
        expense, _, where = label.partition(" | ") if label.lower() != "skip" else ("", "", "")
        source, date, payee, amount, direction = parsed
        entry = LogEntry(datetime.strptime(parts[0].strip(), "%Y-%m-%d %H:%M"), source, date, payee, amount,
                         expense.strip(), where.strip(), direction)
        if f"{entry.date:%Y-%m}" == month:
            entries.append(entry)
    if unreadable:
        print(f"  ! {unreadable} Shortcut log line(s) could not be read")
    return entries
