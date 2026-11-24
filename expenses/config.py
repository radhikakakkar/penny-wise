from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "rules.toml"
MEMORY = ROOT / "memory.json"
EXPENSES = ROOT / "expenses.numbers"
# iCloud Drive > Shortcuts, as synced to this Mac. Read-only for us.
SHORTCUT_LOG = Path.home() / "Library/Mobile Documents/iCloud~is~workflow~my~workflows/Documents/expense_log.tsv"


def statements_dir(month: str) -> Path:
    return ROOT / "statements" / month


def review_path(month: str) -> Path:
    return ROOT / "output" / month / "review.csv"


def assert_local(path: Path) -> Path:
    path = Path(path).resolve()
    if ROOT not in path.parents or "Mobile Documents" in str(path):
        raise PermissionError(f"Refusing to write outside the project folder: {path}")
    return path
