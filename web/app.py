"""Local web page for the monthly flow. Runs only on this Mac: .venv/bin/python web/app.py"""
import contextlib
import io
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pdfplumber
from flask import Flask, abort, redirect, render_template, request, send_file, url_for
from werkzeug.utils import secure_filename

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import run  # noqa: E402
import setup  # noqa: E402
from expenses import config, secrets  # noqa: E402
from expenses.review import read_review, write_review  # noqa: E402
from expenses.secrets import keychain_password  # noqa: E402
from expenses.settings import CREDIT_CATEGORIES, SHORTCUT_STAMP, load_settings  # noqa: E402

app = Flask(__name__)
KINDS = {"idfc": ".pdf", "sbi": ".pdf", "axis": ".pdf", "splitwise": ".csv"}
RULE_FIELDS = ["match", "bank_category", "amount", "direction", "expense", "where", "skip", "whole_word"]


def months() -> list[str]:
    found = {p.name for d in ("statements", "output") for p in (ROOT / d).glob("20*-*") if p.is_dir()}
    return sorted(found | {date.today().strftime("%Y-%m")}, reverse=True)


def capture(fn, *args) -> str:
    """Runs a run.py command and returns what it printed. Never waits for a typed password."""
    out = io.StringIO()
    no_prompt = RuntimeError("No password in Keychain for this statement. Add it on the Setup page.")
    try:
        with contextlib.redirect_stdout(out), patch("getpass.getpass", side_effect=no_prompt):
            fn(*args)
    except (Exception, SystemExit) as e:
        out.write(f"\n! {e}")
    return out.getvalue()


def banners() -> list[str]:
    s = load_settings()
    if SHORTCUT_STAMP.exists() and s.shortcut_outdated():
        return ["Shortcut out of date – rebuild it on Setup and reinstall on your iPhone."]
    return []


def is_locked(pdf: Path) -> bool:
    try:
        with pdfplumber.open(pdf):
            return False
    except Exception:
        return True


def checklist(folder: Path) -> list[str]:
    """Setup steps still missing. Month and Review work without them, just less well."""
    todo = []
    if not config.SETTINGS.exists():
        todo.append("Using example categories. Finish Setup to use your own.")
    if not SHORTCUT_STAMP.exists():
        todo.append("No iPhone Shortcut built yet, so labels will be guesses. Build it on Setup.")
    for kind in ("idfc", "sbi", "axis"):
        locked = [p for p in folder.glob(f"*{kind}*.pdf") if is_locked(p)]
        if locked and not keychain_password(kind):
            todo.append(f"{kind.upper()} statement is password-protected and no password is saved. Add it on Setup.")
    return todo


@app.route("/")
def home():
    return render_template("index.html", month=months()[0], banners=[])


@app.route("/month/<month>", methods=["GET", "POST"])
def month(month):
    folder = config.statements_dir(month)
    log = ""
    if request.method == "POST":
        action = request.form.get("action")
        if action == "upload":
            folder.mkdir(parents=True, exist_ok=True)
            kind = request.form["kind"]
            for f in request.files.getlist("files"):
                if f.filename:
                    name = secure_filename(f.filename)
                    if kind == "splitwise" and name.lower().endswith(".csv"):
                        name = "splitwise.csv"
                    elif kind not in name.lower():
                        name = f"{kind}_{name}"
                    f.save(folder / name)
        elif action == "delete":
            (folder / secure_filename(request.form["file"])).unlink(missing_ok=True)
        elif action == "build":
            log = capture(run.build, month)
        elif action == "write":
            log = capture(run.write, month)
    rows = read_review(config.review_path(month))
    sheet = config.review_path(month).with_name(f"{run.sheet_name(month)}.numbers")
    return render_template(
        "month.html", month=month, title=run.sheet_name(month), months=months(), kinds=KINDS, log=log, banners=banners(), todo_setup=checklist(folder),
        files=sorted(p.name for p in folder.glob("*") if p.is_file() and not p.name.startswith(".")),
        todo=sum(r.label_from in ("guess", "unsure") for r in rows), total=len(rows),
        sheet=sheet.name if sheet.exists() else None)


@app.route("/review/<month>", methods=["GET", "POST"])
def review(month):
    path = config.review_path(month)
    rows = read_review(path)
    if not rows:
        return redirect(url_for("month", month=month))
    if request.method == "POST":
        for r in rows:
            if f"expense_{r.id}" in request.form:
                r.expense = request.form[f"expense_{r.id}"].strip()
                r.where = request.form[f"where_{r.id}"].strip()
                r.label_from = "you"
        write_review(path, rows)
        return redirect(url_for("month", month=month))
    show_all = request.args.get("all") == "1"
    shown = rows if show_all else [r for r in rows if r.label_from in ("guess", "unsure")]
    categories = [*load_settings().colours, "SKIP"]
    return render_template("review.html", month=month, title=run.sheet_name(month), rows=shown, show_all=show_all,
                           categories=categories, banners=banners())


@app.route("/setup", methods=["GET", "POST"])
def settings_page():
    message = ""
    if request.method == "POST":
        action = request.form.get("action")
        if action == "save":
            save_settings(request.form)
            message = "Saved."
        elif action == "shortcut":
            r = subprocess.run([sys.executable, str(ROOT / "tools" / "make_shortcut.py")], capture_output=True, text=True)
            message = r.stdout + r.stderr
        elif action == "password":
            message = save_password(request.form["bank"], request.form["password"])
    s = load_settings()
    shortcuts = sorted(p.name for p in (ROOT / "output" / "shortcut").glob("*.shortcut"))
    return render_template("setup.html", s=s, month=months()[0],
                           credit=CREDIT_CATEGORIES, message=message, shortcuts=shortcuts, banners=banners())


def save_settings(form):
    names = form.getlist("cat_name")
    colours, purposes, on_phone = {}, {}, []
    for i, name in enumerate(names):
        name = name.strip()
        if not name or str(i) == form.get("delete"):
            continue
        colours[name] = form.getlist("cat_colour")[i].lstrip("#")
        if str(i) in form.getlist("cat_phone"):
            on_phone.append(name)
        if picks := setup.as_list(form.getlist("cat_picks")[i]):
            purposes[name] = picks
    old = load_settings()
    config.PROFILE.mkdir(exist_ok=True)
    config.SETTINGS.write_text(setup.settings_toml({
        "sheet": {"group_order": [g for g in old.group_order if g == "*" or g in colours]},
        "colours": colours,
        "guess": {"auto_min": old.auto_min, "auto_max": old.auto_max, "misc_max": old.misc_max},
        "shortcut": {"categories": on_phone},
        "shortcut.purposes": purposes,
        "shortcut.credit_purposes": old.credit_purposes}))

    if "rule_match" not in form:
        return
    rules = []
    columns = {f: form.getlist(f"rule_{f}") for f in RULE_FIELDS}
    for i in range(len(columns["match"])):
        rule = {}
        for f in RULE_FIELDS:
            value = columns[f][i].strip() if i < len(columns[f]) else ""
            if f in ("skip", "whole_word"):
                if value == "yes":
                    rule[f] = True
            elif f == "amount" and value:
                rule[f] = float(value)
            elif f == "direction" and value == "credit":
                rule[f] = value
            elif value and f != "direction":
                rule[f] = value
        if rule.get("match") or rule.get("bank_category"):
            rules.append(rule)
    config.RULES.write_text(setup.rules_toml(rules))


def save_password(bank: str, password: str) -> str:
    if bank not in ("idfc", "sbi", "axis") or not password:
        return "Pick a bank and type the password."
    r = subprocess.run(["security", "add-generic-password", "-U", "-s", secrets.SERVICE, "-a", bank, "-w", password],
                       capture_output=True, text=True)
    return f"{bank.upper()} password saved in Keychain." if r.returncode == 0 else r.stderr


@app.route("/download/<month>")
def download(month):
    path = config.review_path(month).with_name(f"{run.sheet_name(month)}.numbers")
    if not path.exists():
        abort(404)
    return send_file(path, as_attachment=True)


@app.route("/shortcut/<name>")
def shortcut(name):
    folder = ROOT / "output" / "shortcut"
    if name not in {p.name for p in folder.glob("*.shortcut")}:
        abort(404)
    path = folder / name
    return send_file(path, as_attachment=True)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5050)))
