import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILE = ROOT / "profile"                  # yours, git-ignored
EXAMPLE_PROFILE = ROOT / "profile.example"
RULES = PROFILE / "rules.toml"
MEMORY = PROFILE / "memory.json"
SETTINGS = PROFILE / "settings.toml"
EXPENSES = ROOT / "expenses.numbers"
# iCloud Drive > Shortcuts, as synced to this Mac. Read-only for us. EXPENSES_SHORTCUT_LOG overrides it (for testing).
SHORTCUT_LOG = Path(os.environ.get("EXPENSES_SHORTCUT_LOG") or
                    Path.home() / "Library/Mobile Documents/iCloud~is~workflow~my~workflows/Documents/expense_log.tsv")


def statements_dir(month: str) -> Path:
    return ROOT / "statements" / month


def review_path(month: str) -> Path:
    return ROOT / "output" / month / "review.csv"


def assert_local(path: Path) -> Path:
    path = Path(path).resolve()
    if ROOT not in path.parents or "Mobile Documents" in str(path):
        raise PermissionError(f"Refusing to write outside the project folder: {path}")
    return path
