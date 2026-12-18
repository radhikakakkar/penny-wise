"""Personal preferences from profile/settings.toml (falls back to profile.example/)."""
import hashlib
import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import config

CREDIT_CATEGORIES = ["Credits", "Salary"]
SHORTCUT_STAMP = config.ROOT / "output" / "shortcut" / ".built_from"


@dataclass
class Settings:
    colours: dict[str, str]           # category -> hex colour
    group_order: list[str]            # "*" = any category not listed
    purposes: dict[str, list[str]]    # Shortcut quick-picks per category
    credit_purposes: dict[str, list[str]]
    auto_min: float
    auto_max: float
    misc_max: float
    shortcut_categories: list[str]    # categories offered under "Other…" on the phone

    @property
    def debit_categories(self) -> list[str]:
        return [c for c in self.colours if c not in CREDIT_CATEGORIES]

    def shortcut_fingerprint(self) -> str:
        parts = [self.purposes, self.credit_purposes, self.shortcut_categories]
        return hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()

    def shortcut_outdated(self) -> bool:
        return not SHORTCUT_STAMP.exists() or SHORTCUT_STAMP.read_text() != self.shortcut_fingerprint()


def load_settings(path: Path | None = None) -> Settings:
    path = path or (config.SETTINGS if config.SETTINGS.exists() else config.EXAMPLE_PROFILE / "settings.toml")
    s = tomllib.loads(path.read_text())
    return Settings(
        colours=s["colours"],
        group_order=s["sheet"]["group_order"],
        purposes=s["shortcut"]["purposes"],
        credit_purposes=s["shortcut"]["credit_purposes"],
        auto_min=s["guess"]["auto_min"],
        auto_max=s["guess"]["auto_max"],
        misc_max=s["guess"]["misc_max"],
        shortcut_categories=s["shortcut"].get("categories",
                                              [c for c in s["colours"] if c not in CREDIT_CATEGORIES]),
    )
