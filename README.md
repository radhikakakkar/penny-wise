# 💸 Expense Automation

Turns your bank SMS labels and monthly statements into a coloured, sorted Apple Numbers sheet.
It all runs on your Mac. Nothing is uploaded anywhere.

```
iPhone Shortcut  ──►  expense_log.tsv (iCloud)  ─┐
                                                  ├─►  Build  ─►  Review  ─►  November 2026.numbers
Bank / card PDFs + Splitwise CSV  ────────────────┘
```

- **Phone:** each bank SMS asks *"what was this for?"* One tap labels the payment.
- **Statements:** once a month you add the PDFs. They are the full record and catch anything the SMS missed.
- **The app:** matches the two, fills in the rest from your rules and past months, asks you only about
  rows it isn't sure of, and writes the sheet.

Supported today: IDFC savings account, SBI credit card, Axis credit card, and a Splitwise CSV.

---

## 1. Install (once)

You need macOS, Python 3.12+ and Apple Numbers.

```bash
git clone <this repo> expense-automation
cd expense-automation
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 2. Run the web app

```bash
.venv/bin/python web/app.py            # then open http://127.0.0.1:5050
PORT=5051 .venv/bin/python web/app.py  # use another port
```

It's a small local web app, built with Flask. It only listens on `127.0.0.1`, so nothing else on your
network can reach it. Stop it with `Ctrl+C`. Your data is saved in files, so stopping it loses nothing.

| Page | What you do there |
|---|---|
| **How it works** | Overview |
| **Setup** | Categories, iPhone Shortcuts, statement passwords |
| **Month** | Upload → Build → Review → Create sheet |
| **Review** | Fix only the rows the app wasn't sure about |

## 3. Setup (once)

Open **Setup** in the app.

1. **Categories:** name, colour, whether it appears on the phone, and the phone's quick-picks
   (e.g. `auto, groceries, Swiggy`). Click **Save**. `Salary` and `Credits` are built in.
2. **iPhone Shortcuts:** click **Build** and download *Log Expense* and *Log Credit*.
   AirDrop them to your iPhone, tap each, then **Add** (or **Replace** when updating).
   Then in the Shortcuts app: **Automation → + → Message → Message Contains**, one automation per text below,
   with **Run Immediately** on:
   - `debited by Rs` · `spent on your SBI Credit Card` · `Axis Bank Card no` → run **Log Expense**
   - `credited with INR` → run **Log Credit**
3. **Statement passwords:** pick the bank, type the PDF password, **Save**. It goes to the macOS Keychain.

You can skip Setup. The Month page reminds you what's missing, and the app still works using
example categories and its own guesses.

<details><summary>Prefer the terminal?</summary>

```bash
.venv/bin/python setup.py      # asks questions, writes profile/
```
</details>

## 4. Every month (~10 min)

1. **Upload:** that month's IDFC PDF, card PDFs and, optionally, `splitwise.csv`
   (columns `date,expense,amount,where`, with amount = your share).
2. **Build:** reads everything and labels each row. Running it again is safe, because your review answers are kept.
3. **Review:** fix the rows marked *guess* or *unsure*. Type `SKIP` in **Where** to leave a row out.
4. **Create sheet → Download.** In Numbers, click the Where column → *Categorize by This Column*,
   then choose *Sum* on Debited in a category row. Copy the sheet into your main expenses file by hand.

<details><summary>Same thing from the terminal</summary>

```bash
# put PDFs in statements/2026-11/ (file names must contain idfc, sbi or axis)
.venv/bin/python run.py build --month 2026-11
# review output/2026-11/review.csv in Numbers, then Cmd+S
.venv/bin/python run.py write --month 2026-11
```
</details>

### How a row gets its label

The first source that has an answer wins:

1. Your Shortcut tap, matched by bank, amount and date (±2 days)
2. A rule in `profile/rules.toml`, e.g. rent to a landlord, salary from an employer, card-bill payments → SKIP
3. What you chose for that payee last time (`profile/memory.json`)
4. Your last two monthly sheets
5. A guess: small amounts → `auto` or `misc`
6. Otherwise it's marked **unsure** for you to review

---

## File structure

```
expense-automation/
├── web/                     the web app
│   ├── app.py               pages + actions (Flask)
│   ├── templates/           HTML for each page
│   └── static/fonts/        fonts, bundled so the page never calls out
├── expenses/                the engine
│   ├── parsers.py           reads IDFC / SBI / Axis PDFs
│   ├── shortcut_log.py      reads the phone log (SMS + your label)
│   ├── matcher.py           pairs statement rows with phone labels
│   ├── labeller.py          picks Expense + Where (order above)
│   ├── review.py            review.csv; keeps your answers across rebuilds
│   ├── splitwise.py         reads splitwise.csv
│   ├── numbers_io.py        reads past labels, writes the .numbers sheet
│   ├── settings.py          reads profile/settings.toml
│   ├── secrets.py           statement passwords from Keychain
│   └── config.py            every file path in one place
├── run.py                   terminal: build / write
├── setup.py                 terminal: guided setup
├── tools/                   make_shortcut.py, check_parse.py, pdf_layout.py
├── tests/                   tests on fake data only
├── profile.example/         starter settings + rules (what new users get)
│
│   ── created as you use it, never committed ──
├── profile/                 YOUR settings.toml, rules.toml, memory.json
├── statements/<month>/      uploaded PDFs + splitwise.csv
└── output/<month>/          review.csv + the finished .numbers sheet
```

---

## Your data: where it's saved and how it's protected

| What | Where | Committed to git? |
|---|---|---|
| Statement PDFs, Splitwise CSV | `statements/<month>/` | No |
| Draft + finished sheet | `output/<month>/` | No |
| Categories, rules, learned payees | `profile/` | No |
| Statement passwords | macOS Keychain, service `expense-automation` | No, never in a file |
| Phone labels | iCloud Drive → Shortcuts → `expense_log.tsv` | No |

- **Local only.** There's no database, no cloud service and no analytics. The app listens only on `127.0.0.1`,
  and fonts are bundled, so opening a page makes no outside requests.
- **Nothing private in git.** `.gitignore` excludes `profile/`, `statements/`, `output/` and every `*.pdf`,
  `*.csv`, `*.tsv`, `*.numbers` and `*.shortcut` file. The code contains no names, payees or card numbers;
  personal rules live only in `profile/`.
- **Passwords stay in Keychain.** They're read when a PDF needs one and are never written to disk or logs.
  The web app never asks for a password in a prompt; if one is missing it tells you to add it on Setup.
- **Your main expenses file is never changed.** Everything is written inside this folder.
  A guard (`config.assert_local`) refuses any write outside it, or anywhere in iCloud.
  The app only *reads* your local `expenses.numbers` copy (last two months) and the phone log.
- **Uploads are sanitised.** File names are cleaned, and *remove* can't reach outside the month's folder.
- **Debugging without exposing data.** `tools/check_parse.py` masks amounts and names by default.
  Only add `--show` on your own screen.

> Keep the GitHub repo **private** anyway. It holds no personal data, but there's no reason to publish it.

---

## Testing

```bash
.venv/bin/python -m pytest -q
```

To see the app as a brand-new user without touching your own data, run a second copy with its own
phone log and Keychain entry:

```bash
git worktree add ../expense-automation-newuser
cd ../expense-automation-newuser
touch demo_expense_log.tsv
PORT=5051 EXPENSES_SHORTCUT_LOG="$PWD/demo_expense_log.tsv" \
  EXPENSES_KEYCHAIN_SERVICE=expense-automation-test \
  ../expense-automation/.venv/bin/python web/app.py
```

That copy has its own empty `profile/`, `statements/` and `output/`, so your `memory.json` and settings are untouched.

## Troubleshooting

| Problem | Fix |
|---|---|
| A statement reads 0 rows | `.venv/bin/python tools/check_parse.py idfc <file.pdf>` and check the layout |
| "password-protected" | Save that bank's password on Setup |
| "Shortcut out of date" | Setup → Build, then reinstall on the iPhone (Replace) |
| Shortcut says *cannot open file* | Make sure `expense_log.tsv` exists in iCloud Drive → Shortcuts |
| Terminal: *Operation not permitted* on iCloud | System Settings → Privacy → Full Disk Access → add Terminal |
| Build is slow or stuck | Close any dialog open in Numbers; the app gives up after 90 s and carries on |
