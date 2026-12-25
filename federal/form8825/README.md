# Form 8825 (rental real estate, for an 1120-S or 1065)

Fills the IRS Form 8825 from SlowBooks Pro's P&L by Class.

> **No warranty, not tax advice.** See the [main README](../../README.md) for that, setup and the common options.
> Do the main README's setup first, then run the commands below **from the main folder**
> (the one with `taxform` in it).

It works like the [941](../form941/), with one folder per year. You need a class for each property
in SlowBooks.

## Try it first, with made-up figures

```
./taxform 8825 federal/form8825/examples/8825-2025
```

Open `8825-2025.pdf` and `8825-2025-worksheet.txt` in that folder. Then do the same with your own
figures:

## 1. Make a token in SlowBooks

Signed in as an administrator: **Settings → Users and security → API Tokens**. Make one with the
role **read-only**; tick nothing else. Copy it: SlowBooks shows it once.

A read-only token can't change anything, but it can read most of your books and settings. The
script asks only for the year's P&L by Class and the version number, doesn't save or show the
token, and refuses plain `http` to any other computer. **Revoke the token when it's done.**

## 2. Read the year

With your SlowBooks URL ([what's that?](../../OPTIONS.md#--from-which-slowbooks)) and year:

```
./taxform 8825 2026 --from http://localhost:3001
```

Paste the token when asked (nothing shows as you paste). It makes a folder, `filings/8825-2026`:

| File | What |
|---|---|
| `inputs.json` | Yours to fill in (next step) |
| `slowbooks.json` | What was read: each account's total per class, for **all** your classes |
| `8825-2026.pdf` | The form, still editable. Properties A–D are on page 1, E–H on page 2 |
| `8825-2026-detail.csv` | Every amount behind every box, by property, line and account |
| `8825-2026-worksheet.txt` | Totals per property, from SlowBooks' net income to the form's, and the checks |
| `f8825-blank.pdf` | The blank form it was filled on |

**Cash or accrual?** You get the basis SlowBooks' reports are set to. If your return uses the
other, add `--basis cash` or `--basis accrual`. The worksheet says which was used.

To keep your filings somewhere else, give a folder with the year in its name instead:
`./taxform 8825 ~/Taxes/8825-2026 --from ...`

## 3. Fill in `inputs.json`

The first one is a start: a property for each class with an account named "Rental Income...", and
common account names for the lines. A new year starts from the last one's, without its days,
depreciation, replaced lines, and lines 21 and 22. Here is
[a filled-in example](examples/8825-2025/inputs.json).

| Setting | What |
|---|---|
| `name`, `ein` | The company's. |
| `properties` | In the order they go on the form (A, B, C, ...). See below. |
| `lines` | Which accounts go on which line, e.g. `"12": ["Utilities*"]`. See below. |
| `allocate_by_rents` | Classes holding costs shared by all properties (a management fee booked to the parent class). Each account is spread by the properties' shares of gross rents (line 2a). |
| `ignore_classes` | Classes that don't belong on this form: your other businesses, a property sold before the year. |
| `ignore_accounts` | Accounts to leave out everywhere. |
| `include_subclasses` | `true` (default): a class takes in its sub-classes, so `Rentals:12 Maple St` includes `Rentals:12 Maple St:Shop`. |
| `line21`, `line22a`, `line22b` | If they apply. `line22b` is a list of `{"name": "", "ein": ""}`. |

Each **property**:

| Setting | What |
|---|---|
| `classes` | Its SlowBooks class, or several. |
| `address` | Two lines on the form, broken at the first comma (or put `\n` where you want it). |
| `type` | The form's code, 1–8. |
| `fair_rental_days`, `personal_use_days` | |
| `depreciation` | Line 14, from your depreciation schedule. Books usually don't carry it. |
| `other_code` | Column c, A–I. Usually left out. |
| `lines` | Replaces a line for this property, e.g. `{"5": 600}`. |

**Accounts on lines:**

- `*` stands for anything. SlowBooks names a sub-account `Parent: Child`, so start with the
  parent (`"Rental Income*"`) or with a `*` (`"*Lease Receipts*"`).
- An account that matches no line goes on **2b** (other income) or **17** (other deductions), and
  a `check:` line names it. Rent that lands on 2b by mistake also throws off `allocate_by_rents`.

## 4. Fill it again

```
./taxform 8825 2026
```

Without `--from` it doesn't contact SlowBooks: it uses what was saved, so it needs no token and
gives the same figures even if the books have changed since. Do this as often as you like.

Read every `check:` line (they're in the worksheet too). They name classes that aren't on the
form, accounts that matched no line, names that match nothing in SlowBooks, settings that weren't
used, missing days or depreciation, and negative lines.

The PDF is still a form you can type in. Do that last: a new run starts over. (The files before it
are kept as `...-previous`, one back only.) With `--flatten` you get a separate `...-flat.pdf`,
without anything you typed into the other PDF.

**Keep the folder** with your tax records.

## 8825 tips

- **Address cut off after the first line?** That's Mac Preview, not the file: see the
  [main README](../../README.md).
- **More than 8 properties:** page 2 again for each further 4, as `8825-2026-page2-2.pdf`,
  `...-page2-3.pdf`. `--flatten` puts them all in one file.
- **Line 17** needs its items listed on Schedule A (Form 8825), which the script doesn't fill. Use
  the line 17 rows of the detail file.
- **Whole dollars.** Each box is rounded; 2c, 18, 19 and lines 20a, 20b, 23 are added from the
  rounded boxes so every column foots. Totals can differ from SlowBooks by a few dollars.
- **Which properties belong** (one with no rent, one sold mid-year, a house and shop on one lot
  as one property or two) is a return question: ask your preparer.
- **Calendar years only.**
- **Each folder keeps its own blank form,** so filling an old year again uses the form it was
  first filled on. To change it, use `--form`.
- **A SlowBooks with several companies:** add [`--company`](../../OPTIONS.md#--company-which-company-in-it).
- The box map is read from the form's own structure and was checked on **Rev. December 2025**; the
  script warns on another. `./taxform 8825 --labels labels.pdf` shows where everything goes.

## Test

In this folder: `../../.venv/bin/python -m unittest` (made-up figures only).
