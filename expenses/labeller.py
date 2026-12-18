"""Order: Shortcut label > rules.toml > payee memory > past sheets > guesses > unsure."""
import json
import re
import tomllib
from pathlib import Path

from .parsers import Txn
from .shortcut_log import LogEntry

NOT_MERCHANTS = {"auto", "misc", "groceries", "rent", "salary", "mumma", "papa", "dinner",
                 "office lunch", "office snacks", "tailor", "parlour", "nails", "shopping"}
BANK_CATEGORY_WHERE = {"food and drinks": "Here & There", "shopping": "Shopping"}


def clean_payee(text: str) -> str:
    return " ".join(re.sub(r"^UPI-", "", text.strip(), flags=re.I).split())


def payee_key(text: str) -> str:
    return clean_payee(text).lower()


def load_rules(path: Path) -> list[dict]:
    """Your rules, or the example rules until you have your own."""
    from .config import EXAMPLE_PROFILE
    path = path if path.exists() else EXAMPLE_PROFILE / "rules.toml"
    return tomllib.loads(path.read_text()).get("rule", []) if path.exists() else []


def load_memory(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def save_memory(path: Path, memory: dict):
    path.write_text(json.dumps(memory, indent=1, sort_keys=True, ensure_ascii=False))


def _rule_hits(rule: dict, t: Txn) -> bool:
    if t.direction != rule.get("direction", "debit"):
        return False
    if "match" in rule:
        word = re.escape(rule["match"])
        pattern = rf"\b{word}\b" if rule.get("whole_word") else word
        if not re.search(pattern, t.description, re.I):
            return False
    if "amount" in rule and abs(rule["amount"] - t.amount) > 0.01:
        return False
    if "bank_category" in rule and rule["bank_category"].lower() != t.bank_category.lower():
        return False
    return True


class Labeller:
    def __init__(self, rules: list[dict], memory: dict, history: list[tuple[str, str]],
                 auto_range=(45, 90), misc_max=300):
        self.rules, self.memory = rules, memory
        self.auto_range, self.misc_max = auto_range, misc_max
        known = {}
        for expense, where in history:
            key = expense.strip().lower()
            if len(key) >= 4 and key not in NOT_MERCHANTS and where not in ("Rent", "Salary"):
                known.setdefault(key, (expense.strip(), where))
        self.merchants = sorted(known.items(), key=lambda kv: -len(kv[0]))  # longest name wins

    def label(self, t: Txn, entry: LogEntry | None = None) -> tuple[str, str, str]:
        """Returns (expense, where, label_from)."""
        if entry and not entry.skipped:
            return entry.expense, entry.where, "shortcut"
        for rule in self.rules:
            if _rule_hits(rule, t):
                if rule.get("skip"):
                    return clean_payee(t.description), "SKIP", "rule"
                return rule.get("expense", clean_payee(t.description)), rule.get("where", ""), "rule"
        if t.direction == "credit":
            return clean_payee(t.description), "Credits", "unsure"
        if remembered := self.memory.get(payee_key(t.description)):
            return *remembered, "memory"
        for key, (expense, where) in self.merchants:
            if re.search(rf"\b{re.escape(key)}\b", t.description, re.I):
                return expense, where, "history"
        return self._guess(t)

    def _guess(self, t: Txn) -> tuple[str, str, str]:
        if where := BANK_CATEGORY_WHERE.get(t.bank_category.lower()):
            return clean_payee(t.description), where, "guess"
        to_person = t.payment_type.lower().startswith("upi") or t.description.upper().startswith("UPI-")
        if to_person and self.auto_range[0] <= t.amount <= self.auto_range[1]:
            return "auto", "Here & There", "guess"
        if to_person and t.amount <= self.misc_max:
            return "misc", "Here & There", "guess"
        return clean_payee(t.description), "", "unsure"
