# Expense Automation

Turns your Shortcut log + bank/card statements into a month sheet.
Everything runs on this Mac. Nothing is written to the iCloud `expenses` file.

## Folder
```
expense-automation/
  expenses.numbers          your local copy (only read, to learn past labels)
  rules.toml                fixed rules (Mumma, Papa, Rent, FD, Salary...)
  statements/2026-11/       put that month's PDFs here
  output/2026-11/review.csv the draft you check
  output/2026-11/November 2026.numbers   the finished sheet
```

## One-time setup
0. `cp rules.example.toml rules.toml` and put in your real names (rules.toml is never committed).
1. Save statement passwords in Keychain (once per bank):
   ```
   security add-generic-password -s expense-automation -a idfc -w
   security add-generic-password -s expense-automation -a sbi -w
   security add-generic-password -s expense-automation -a axis -w
   ```
2. Install the Shortcut:
   - AirDrop `output/shortcut/Log Expense.shortcut` to your iPhone, tap it, Add Shortcut.
     (To rebuild it: `.venv/bin/python tools/make_shortcut.py`)
   - Shortcuts app > Automation > + > **Message** > "Message Contains", one automation each:
     `debited by Rs` · `spent on your SBI Credit Card` · `Axis Bank Card no`
   - Set **Run Immediately**, action **Run Shortcut > Log Expense**, input **Message**.

## Every month (example: November, done on 1–2 Dec)
1. **During the month** – answer the Shortcut prompt after each payment.
   Pick `Skip` for mutual funds, card bill payments and Splitwise settle-ups.
2. **Download** that month's statements into `statements/2026-11/`
   (IDFC, plus whichever card statements are out).
   File names must contain `idfc`, `sbi` or `axis`, e.g. `idfc_nov.pdf`.
3. **Build the draft**
   ```
   cd ~/my_projects/expense-automation
   .venv/bin/python run.py build --month 2026-11
   ```
4. **Review** `output/2026-11/review.csv` in Numbers.
   Fix only rows marked `guess` or `unsure`, then just save (Cmd+S).
5. **Write the sheet**
   ```
   .venv/bin/python run.py write --month 2026-11
   ```
   Creates `output/2026-11/November 2026.numbers`: rows grouped by Where, each group under a
   grey header with its live total, coloured like your sheets. (Numbers opens briefly to add the totals.)
6. **Copy into iCloud** (by hand): open that file, right-click the sheet tab > Copy,
   then in your iCloud `expenses` > Edit > Paste.

## Finishing a month you already drafted (e.g. mid-month test)
1. Replace the IDFC PDF in `statements/2026-11/` with the full-month one (keep the card PDFs).
2. Run `build` – your earlier answers are kept; only new rows need review.
3. Review new `guess` / `unsure` rows, Cmd+S, run `write`.
4. In iCloud, delete any draft November sheet you pasted earlier, then paste the new one.

## Where the code lives
```
run.py                  the two commands: build, write
expenses/parsers.py     reads IDFC / SBI / Axis PDFs
expenses/secrets.py     gets PDF passwords from Keychain
expenses/shortcut_log.py reads the Shortcut log (SMS + your label)
expenses/matcher.py     pairs statement rows with Shortcut entries
expenses/labeller.py    picks expense + where (Shortcut > rules > memory > past sheets > guess)
expenses/review.py      writes / reads review.csv, keeps your answers
expenses/numbers_io.py  reads past labels; writes the formatted month sheet
expenses/config.py      all file paths
tools/                  check_parse.py, pdf_layout.py, make_shortcut.py
tests/                  tests on fake data
rules.toml, memory.json your rules and learned payees
```

## If something looks wrong
- Check one statement is read fully:
  `.venv/bin/python tools/check_parse.py idfc|sbi|axis <file.pdf>` (add `--show` to see real values – don't share that).
- Running `build` again is safe – it keeps your review answers.
- Colours for each category are in `expenses/numbers_io.py` (`COLOURS`).
