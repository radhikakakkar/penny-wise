from datetime import datetime

import pytest

from expenses.config import ROOT, assert_local
from expenses.labeller import Labeller
from expenses.matcher import match
from expenses.parsers import Txn
from expenses.review import Row, keep_your_fixes, write_review, you_saved_it
from expenses.splitwise import read_splitwise
from expenses.shortcut_log import LogEntry, parse_sms, read_log

D = datetime
IDFC_SMS = "Your A/c XX0000 debited by Rs. 50.00 on 17/11/26; Ravi  K credited. RRN 1234. Team IDFC FIRST Bank"
IDFC_CREDIT_SMS = "Your A/C XXXXX000000 is credited with INR 30,000.00 on 12/11/26 21:11. Your new balance is INR 1. Team IDFC FIRST Bank"
SBI_SMS = "Rs.27.00 spent on your SBI Credit Card ending with 1111 at MEENA STORES on 16-11-26 via UPI (Ref No. 123)"
AXIS_SMS = "Spent INR 999 Axis Bank Card no. XX9999 29-09-26 14:52:15 IST STREAMCO* Avl Limit: INR 1 Not you?"
RULES = [
    {"match": "Asha Mehta", "expense": "Mumma", "where": "Bills"},
    {"match": "Rohan Verma", "amount": 25500, "expense": "Rent", "where": "Rent"},
    {"match": "Fd", "whole_word": True, "expense": "FD", "where": "FD"},
    {"bank_category": "Credit Card Bill", "skip": True},
    {"match": "PAYMENT RECEIVED", "direction": "credit", "skip": True},
    {"match": "Acme Corp", "direction": "credit", "expense": "Salary", "where": "Salary"},
]


def test_sms_parsing():
    assert parse_sms(IDFC_SMS) == ("IDFC", D(2026, 11, 17), "Ravi K", 50.0, "debit")
    assert parse_sms(IDFC_CREDIT_SMS) == ("IDFC", D(2026, 11, 12), "", 30000.0, "credit")
    assert parse_sms(SBI_SMS) == ("Cc-SBI", D(2026, 11, 16), "MEENA STORES", 27.0, "debit")
    assert parse_sms(AXIS_SMS.replace(" XX9999 ", " XX9999\n")) == ("Cc-Axis", D(2026, 9, 29), "STREAMCO*", 999.0, "debit")
    assert parse_sms("random promo sms") is None


def test_read_log_filters_month_and_reads_labels(tmp_path):
    log = tmp_path / "log.tsv"
    log.write_text(f"2026-11-17 09:12\tauto | Here & There\t{IDFC_SMS}\n"
                   f"2026-11-16 18:40\tSkip\t{SBI_SMS}\n"
                   f"2026-09-29 14:52\tClaude | Bills\t{AXIS_SMS}\n")
    entries = read_log(log, "2026-11")
    assert [(e.expense, e.where, e.skipped) for e in entries] == [("auto", "Here & There", False), ("", "", True)]


def test_match_same_card_amount_within_two_days():
    txns = [Txn("IDFC", D(2026, 11, 18), "Ravi K", 50.0, "debit"),
            Txn("Cc-SBI", D(2026, 11, 16), "UPI-MEENA STORES", 27.0, "debit")]
    e1 = LogEntry(D(2026, 11, 17), "IDFC", D(2026, 11, 17), "Ravi K", 50.0, "auto", "Here & There")
    e2 = LogEntry(D(2026, 11, 20), "Cc-Axis", D(2026, 11, 20), "X", 27.0, "misc", "Here & There")
    pairs, leftovers = match(txns, [e1, e2])
    assert pairs == {0: e1} and leftovers == [e2]


def test_credit_log_entry_matches_statement_credit_only():
    credit = LogEntry(D(2026, 11, 12), "IDFC", D(2026, 11, 12), "", 30000.0, "Paid back", "Credits", "credit")
    txns = [Txn("IDFC", D(2026, 11, 12), "Rent payment", 30000.0, "debit"),
            Txn("IDFC", D(2026, 11, 12), "Kiran", 30000.0, "credit")]
    assert match(txns, [credit])[0] == {1: credit}


def test_label_priority():
    lab = Labeller(RULES, {"meena stores": ["groceries", "Here & There"]}, [("Swiggy", "Here & There"), ("auto", "Here & There")])
    t = lambda desc, amt, **kw: Txn(kw.pop("source", "IDFC"), D(2026, 11, 5), desc, amt, kw.pop("direction", "debit"), **kw)
    entry = LogEntry(D(2026, 11, 5), "IDFC", D(2026, 11, 5), "Asha Mehta", 5000, "gift", "For Ri")
    assert lab.label(t("Asha Mehta", 5000), entry) == ("gift", "For Ri", "shortcut")
    assert lab.label(t("Asha Mehta", 5000)) == ("Mumma", "Bills", "rule")
    assert lab.label(t("Rohan Verma", 25500))[2] == "rule"
    assert lab.label(t("Rohan Verma", 1000))[2] != "rule"
    assert lab.label(t("To 123 Fd Booking", 50000)) == ("FD", "FD", "rule")
    assert lab.label(t("Sbi Cards", 9000, bank_category="Credit Card Bill"))[1] == "SKIP"
    assert lab.label(t("Acme Corp Pvt", 150000, direction="credit")) == ("Salary", "Salary", "rule")
    assert lab.label(t("PAYMENT RECEIVED 000ABC", 9000, direction="credit"))[1] == "SKIP"
    assert lab.label(t("Kiran", 500, direction="credit")) == ("Kiran", "Credits", "unsure")
    assert lab.label(t("UPI-MEENA STORES", 27, source="Cc-SBI")) == ("groceries", "Here & There", "memory")
    assert lab.label(t("SWIGGY BANGALORE IN", 350, source="Cc-SBI")) == ("Swiggy", "Here & There", "history")
    assert lab.label(t("Ravi K", 56, payment_type="UPI payment"))[:2] == ("auto", "Here & There")
    assert lab.label(t("Ravi K", 150, payment_type="UPI payment"))[:2] == ("misc", "Here & There")
    assert lab.label(t("UNKNOWN STORE IN", 2500, source="Cc-Axis"))[2] == "unsure"


def test_rebuild_keeps_your_answers_but_shortcut_wins():
    mk = lambda id_, exp, src: Row(id_, "2026-11-05", "IDFC", "x", 60, "debit", exp, "Here & There", src, "")
    old = [mk("r1", "hawkers", "guess"), mk("r2", "hawkers", "guess"), mk("r3", "auto", "guess")]
    fresh = lambda: [mk("r1", "auto", "guess"), mk("r2", "auto", "shortcut"), mk("r3", "auto", "guess")]
    new = keep_your_fixes(fresh(), old, reviewed=True)
    assert [(r.expense, r.label_from) for r in new] == [("hawkers", "you"), ("auto", "shortcut"), ("auto", "you")]
    untouched = keep_your_fixes(fresh(), old, reviewed=False)
    assert [r.label_from for r in untouched] == ["guess", "shortcut", "guess"]


def test_saving_the_review_marks_it_reviewed(tmp_path):
    path = tmp_path / "review.csv"
    write_review(path, [Row("r1", "2026-11-05", "IDFC", "x", 60, "debit", "auto", "Here & There", "guess", "")])
    assert not you_saved_it(path)
    path.write_text(path.read_text() + "\n")
    assert you_saved_it(path)


def test_never_writes_outside_project():
    with pytest.raises(PermissionError):
        assert_local("/Users/someone/Library/Mobile Documents/com~apple~Numbers/Documents/expenses.numbers")
    assert assert_local(ROOT / "expenses.numbers")


def test_splitwise_rows_use_your_share_and_month(tmp_path):
    (tmp_path / "splitwise.csv").write_text("date,expense,amount,where\n2026-11-03,Mcd,200,Here & There\n"
                                           "2026-12-01,Later,50,Here & There\n2026-11-21,Flights,\"12,300\",Pune\n")
    rows = read_splitwise(tmp_path, "2026-11")
    assert [(r.card, r.expense, r.amount, r.where, r.label_from) for r in rows] == [
        ("Splitwise", "Mcd", 200.0, "Here & There", "splitwise"), ("Splitwise", "Flights", 12300.0, "Pune", "splitwise")]


def test_setup_writes_a_profile_that_loads(tmp_path, monkeypatch):
    import builtins
    import tomllib

    import setup
    from expenses import config
    from expenses.settings import load_settings

    monkeypatch.setattr(config, "PROFILE", tmp_path)
    monkeypatch.setattr(config, "SETTINGS", tmp_path / "settings.toml")
    monkeypatch.setattr(config, "RULES", tmp_path / "rules.toml")
    answers = iter([
        "y",                      # use default categories
        "Travel",                 # extra category
        "aaaaaa",                 # its colour
        "",                       # accept order
        "",                       # accept phone categories
        "", "", "", "", "", "", "", "",  # accept quick-picks per category
        "", "", "",               # accept auto/misc ranges
        "Asha Mehta", "Mumma", "Bills", "",  # one family member
        "Rohan Verma", "25500",   # landlord + rent
        "Rohan Verma",            # Splitwise friend
        "Acme Corp",              # employer
        "n", "n", "n",            # no passwords
        "n",                      # don't build Shortcuts
    ])
    monkeypatch.setattr(builtins, "input", lambda _="": next(answers))
    setup.main()

    s = load_settings(tmp_path / "settings.toml")
    assert s.colours["Travel"] == "aaaaaa" and "Salary" in s.colours and s.auto_max == 90
    rules = tomllib.loads((tmp_path / "rules.toml").read_text())["rule"]
    assert rules[0] == {"match": "Asha Mehta", "expense": "Mumma", "where": "Bills"}
    assert [r.get("skip") for r in rules[1:3]] == [None, True]  # rent before the settle-up skip


def test_example_profile_loads():
    from expenses import config
    from expenses.settings import load_settings
    s = load_settings(config.EXAMPLE_PROFILE / "settings.toml")
    assert "Credits" in s.colours and "Credits" not in s.debit_categories
