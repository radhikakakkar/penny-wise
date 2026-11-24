"""review.csv: the draft you edit. Only `expense` and `where` are meant to be changed.
Saved from Numbers with Cmd+S (as review.numbers, or a Numbers file named .csv) also works."""
import csv
import hashlib
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d %b %Y", "%m/%d/%Y")


@dataclass
class Row:
    id: str
    date: str
    card: str
    payee: str
    amount: float
    type: str          # debit | credit
    expense: str
    where: str
    label_from: str    # shortcut | rule | memory | history | guess | unsure | you
    suggested: str     # the script's first proposal
    note: str = ""


def row_id(card, date, amount, payee, n) -> str:
    raw = f"{card}|{date:%Y-%m-%d}|{amount:.2f}|{payee.lower()}|{n}"
    return "r" + hashlib.sha1(raw.encode()).hexdigest()[:8]  # 'r' stops Numbers reading it as a number


def parse_date(text: str) -> datetime:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text.strip(), fmt)
        except ValueError:
            pass
    raise ValueError(f"Unrecognised date: {text!r}")


def _is_numbers(path: Path) -> bool:
    return path.is_dir() or path.read_bytes()[:2] == b"PK"


def _raw_rows(path: Path) -> list[dict]:
    if _is_numbers(path):
        import shutil
        import tempfile
        from numbers_parser import Document
        with tempfile.TemporaryDirectory() as tmp:  # library insists on a .numbers extension
            copy = Path(tmp) / "review.numbers"
            (shutil.copytree if path.is_dir() else shutil.copy)(path, copy)
            table = Document(str(copy)).sheets[0].tables[0].rows(values_only=True)
        header = [str(h) for h in table[0]]
        fmt = lambda v: "" if v is None else f"{v:%Y-%m-%d}" if isinstance(v, datetime) else str(v)
        return [dict(zip(header, map(fmt, row))) for row in table[1:]]
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def latest_review(path: Path) -> Path:
    """review.csv or review.numbers, whichever you saved last."""
    found = [p for p in (path, path.with_suffix(".numbers")) if p.exists()]
    return max(found, key=lambda p: p.stat().st_mtime) if found else path


def read_review(path: Path) -> list[Row]:
    path = latest_review(path)
    if not path.exists():
        return []
    rows = _raw_rows(path)
    names = {f.name for f in fields(Row)}
    out = []
    for r in rows:
        if not r.get("id"):
            continue
        r = {k: (v or "").strip() for k, v in r.items() if k in names}
        r["amount"] = float(r["amount"].replace(",", "").replace("₹", "") or 0)
        out.append(Row(**r))
    return out


def _fingerprint(path: Path) -> Path:
    return path.with_name(".last_build")


def you_saved_it(path: Path) -> bool:
    """True if the review file changed since build last wrote it, i.e. you reviewed it."""
    latest, mark = latest_review(path), _fingerprint(path)
    if not latest.exists():
        return False
    if latest.is_dir() or not mark.exists():
        return True
    return hashlib.sha1(latest.read_bytes()).hexdigest() != mark.read_text()


def keep_your_fixes(new: list[Row], old: list[Row], reviewed: bool) -> list[Row]:
    """Carries your answers into a rebuild. A saved review counts every guess/unsure row as answered.
    A new Shortcut label still wins."""
    previous = {r.id: r for r in old}
    for r in new:
        p = previous.get(r.id)
        if not p or r.label_from == "shortcut":
            continue
        answered = p.label_from == "you" or (reviewed and (
            p.label_from in ("guess", "unsure") or (p.expense, p.where) != (r.expense, r.where)))
        if answered:
            r.expense, r.where, r.label_from = p.expense, p.where, "you"
    return new


def write_review(path: Path, rows: list[Row]):
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.type == "credit", parse_date(r.date)))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=[f.name for f in fields(Row)])
        w.writeheader()
        w.writerows(asdict(r) for r in rows)
    _fingerprint(path).write_text(hashlib.sha1(path.read_bytes()).hexdigest())
