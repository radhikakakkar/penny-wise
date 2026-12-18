"""One-time setup: asks a few questions and writes your profile/ (git-ignored).
Run: .venv/bin/python setup.py      Press Enter to accept the [default] shown."""
import json
import subprocess
import sys

from expenses import config, secrets
from expenses.settings import CREDIT_CATEGORIES, load_settings

GENERIC_RULES = [
    {"match": "Fd", "whole_word": True, "expense": "FD", "where": "FD"},
    {"bank_category": "Investment", "expense": "Mutual fund (Coin)", "where": "Mutual Fund"},
    {"bank_category": "Credit Card Bill", "skip": True},
    {"match": "PAYMENT RECEIVED", "direction": "credit", "skip": True},
    {"match": "PAYMENT #", "direction": "credit", "skip": True},
    {"match": "REWARD", "direction": "credit", "expense": "Reward points", "where": "Credits"},
]


def ask(question: str, default: str = "") -> str:
    answer = input(f"{question} [{default}]: " if default else f"{question}: ").strip()
    return answer or default


def yes(question: str, default: bool = True) -> bool:
    return ask(f"{question} (y/n)", "y" if default else "n").lower().startswith("y")


def as_list(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


def toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(toml_value(x) for x in v) + "]"
    return json.dumps(v, ensure_ascii=False)  # JSON strings are valid TOML strings


def settings_toml(s: dict) -> str:
    lines = []
    for table, values in s.items():
        lines.append(f"[{table}]")
        lines += [f"{toml_value(k)} = {toml_value(v)}" for k, v in values.items()]
        lines.append("")
    return "\n".join(lines)


def rules_toml(rules: list[dict]) -> str:
    return "\n".join("[[rule]]\n" + "\n".join(f"{k} = {toml_value(v)}" for k, v in r.items()) + "\n"
                     for r in rules)


def ask_categories(defaults: dict[str, str]) -> dict[str, str]:
    print("\nCategories (the 'Where' column). Default:", ", ".join(defaults))
    if yes("Use these?"):
        colours = dict(defaults)
    else:
        colours = {}
        print("Enter one per line as  Name, hexcolour  (e.g. Groceries, 7ed957). Empty line to finish.")
        while line := input("  > ").strip():
            name, _, colour = line.partition(",")
            colours[name.strip()] = colour.strip().lstrip("#") or "d5d5d5"
    for extra in as_list(ask("Any extra categories to add? (comma separated)", "")):
        colours[extra] = ask(f"  Colour for {extra} (hex)", "d5d5d5").lstrip("#")
    for name in CREDIT_CATEGORIES:
        colours.setdefault(name, defaults.get(name, "d5d5d5"))
    return colours


def ask_order(colours: dict[str, str], default: list[str]) -> list[str]:
    known = [c for c in default if c in colours or c == "*"]
    known += [c for c in colours if c not in known]
    print("\nOrder of groups in the sheet ('*' = anything else):")
    return as_list(ask("Order", ", ".join(known)))


def ask_purposes(categories: list[str], defaults: dict[str, list[str]]) -> dict[str, list[str]]:
    print("\nShortcut quick-picks: purposes you pick on your phone, per category (comma separated).")
    out = {}
    for category in categories:
        picks = as_list(ask(f"  {category}", ", ".join(defaults.get(category, []))))
        if picks:
            out[category] = picks
    return out


def ask_people() -> list[dict]:
    print("\nFixed payees (leave empty to skip).")
    rules = []
    while name := ask("  Family member's name as it appears in your bank statement"):
        rules.append({"match": name, "expense": ask("    Label", "Family"), "where": ask("    Category", "Bills")})
    if landlord := ask("  Landlord's name (rent payee)"):
        rules.append({"match": landlord, "amount": float(ask("    Monthly rent", "0")), "expense": "Rent", "where": "Rent"})
    for friend in as_list(ask("  Splitwise friends you settle up with by UPI (comma separated)")):
        rules.append({"match": friend, "skip": True})
    if employer := ask("  Employer name on your salary credit"):
        rules.append({"match": employer, "direction": "credit", "expense": "Salary", "where": "Salary"})
    return rules


def save_passwords():
    print("\nStatement passwords are kept in macOS Keychain, never in a file.")
    for bank in ("idfc", "sbi", "axis"):
        if yes(f"  Save the {bank.upper()} statement password now?", False):
            subprocess.run(["security", "add-generic-password", "-U", "-s", secrets.SERVICE, "-a", bank, "-w"])


def main():
    if config.SETTINGS.exists() and not yes(f"{config.PROFILE} already exists. Overwrite settings and rules?", False):
        sys.exit("Nothing changed.")
    base = load_settings(config.EXAMPLE_PROFILE / "settings.toml")

    colours = ask_categories(base.colours)
    order = ask_order(colours, base.group_order)
    debit = [c for c in colours if c not in CREDIT_CATEGORIES]
    on_phone = as_list(ask("\nCategories to offer on the phone under 'Other…'", ", ".join(debit)))
    purposes = ask_purposes(on_phone, base.purposes)
    print("\nSmall UPI payments to a person are guessed as 'auto' or 'misc'.")
    guess = {"auto_min": float(ask("  auto from ₹", str(base.auto_min))),
             "auto_max": float(ask("  auto up to ₹", str(base.auto_max))),
             "misc_max": float(ask("  misc up to ₹", str(base.misc_max)))}
    personal_rules = ask_people()

    config.PROFILE.mkdir(exist_ok=True)
    config.SETTINGS.write_text(settings_toml({
        "sheet": {"group_order": order}, "colours": colours, "guess": guess,
        "shortcut": {"categories": on_phone}, "shortcut.purposes": purposes, "shortcut.credit_purposes": base.credit_purposes}))
    config.RULES.write_text(rules_toml(personal_rules + GENERIC_RULES))
    print(f"\nSaved {config.SETTINGS} and {config.RULES.name}")

    save_passwords()
    if yes("\nBuild the iPhone Shortcuts now?"):
        subprocess.run([sys.executable, str(config.ROOT / "tools" / "make_shortcut.py")])
    print("\nDone. Next: see README > Every month.")


if __name__ == "__main__":
    main()
