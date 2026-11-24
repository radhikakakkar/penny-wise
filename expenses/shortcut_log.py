"""Reads the Shortcut log: one line per SMS -> `time <tab> purpose | category <tab> SMS`."""
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

AMT = r"(?P<amt>[\d,]+(?:\.\d+)?)"
SMS_PATTERNS = {
    "IDFC": (rf"debited by Rs\.? ?{AMT} on (?P<date>\d{{2}}/\d{{2}}/\d{{2}}); (?P<payee>.+?) credited", "%d/%m/%y"),
    "Cc-SBI": (rf"Rs\.? ?{AMT} spent on your SBI Credit Card .*? at (?P<payee>.+?) on (?P<date>\d{{2}}-\d{{2}}-\d{{2}})", "%d-%m-%y"),
    "Cc-Axis": (rf"Spent INR {AMT} Axis Bank Card no\. \S+ (?P<date>\d{{2}}-\d{{2}}-\d{{2}}) [\d:]+ IST (?P<payee>.+?) Avl Limit", "%d-%m-%y"),
}
SMS_PATTERNS = {k: (re.compile(p, re.I), fmt) for k, (p, fmt) in SMS_PATTERNS.items()}


@dataclass
class LogEntry:
    logged_at: datetime
    source: str
    date: datetime
    payee: str
    amount: float
    expense: str = ""
    where: str = ""

    @property
    def skipped(self) -> bool:
        return not self.expense


def parse_sms(sms: str):
    sms = " ".join(sms.split())
    for source, (pattern, fmt) in SMS_PATTERNS.items():
        if m := pattern.search(sms):
            amount = float(m["amt"].replace(",", ""))
            return source, datetime.strptime(m["date"], fmt), " ".join(m["payee"].split()), amount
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
        entry = LogEntry(datetime.strptime(parts[0].strip(), "%Y-%m-%d %H:%M"), *parsed,
                         expense.strip(), where.strip())
        if f"{entry.date:%Y-%m}" == month:
            entries.append(entry)
    if unreadable:
        print(f"  ! {unreadable} Shortcut log line(s) could not be read")
    return entries
