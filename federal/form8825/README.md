# Form 8825 (rental real estate, for an 1120-S or 1065)

Fills the IRS Form 8825 from SlowBooks Pro's P&L by Class.

> **No warranty, not tax advice.** See the [main README](../../README.md) for that, setup and the common options.
> Do the main README's setup first, then run the commands below **from this folder**. They use the
> Python that setup installed (`../../.venv/bin/python`; on Windows, `..\..\.venv\Scripts\python`).

## Try it first, with made-up figures

```
../../.venv/bin/python fill_8825.py examples/pl_by_class.example.csv examples/8825.example.json try_8825.pdf
```

Open `try_8825.pdf`. Then do the same with your own figures:

## 1. Get the P&L by Class, long layout

Signed in, open (with your year's dates):

```
<your SlowBooks address>/api/reports/profit-loss-by-class/csv?start_date=2025-01-01&end_date=2025-12-31&layout=long
```

It downloads a CSV with one row per account and class. (The screen's Save CSV gives the wide
grid, which the script doesn't read.)

## 2. Write the config

Copy `examples/8825.example.json`. It says:

- **properties**, in the order they go on the form (A, B, C, …). Each has:
  - `classes`: the SlowBooks class(es) for that property. Subclasses count too
    (`include_subclasses`, on by default), so `Rentals:12 Maple St` takes in
    `Rentals:12 Maple St:House` and `:Shop`.
  - `address`: two lines on the form, broken at the first comma (or put `\n` where you want it).
  - `type` (code 1–8), `other_code` (column c, A–I, usually blank), `fair_rental_days`,
    `personal_use_days`.
  - `depreciation`: line 14, from your depreciation schedule. Books usually don't carry it.
  - `lines`: override any line for this property, e.g. `{"5": 600}`.
- **lines**: which accounts go on which line, by account name with `*` wildcards
  (`"12": ["Utilities*"]`). Lines 15 and 16 are reserved and refused.
  - SlowBooks writes a sub-account as `Parent: Child`, so start the pattern with the parent
    (`"Rental Income*"`) or with a `*` (`"*Lease Receipts*"`).
  - An income account on a property that matches no line goes on **2b** (other income), and an
    expense account on **17** (other deductions). A `check:` line names each one: rent that
    lands on 2b by mistake also throws off `allocate_by_rents`.
  - `ignore_accounts` leaves accounts out entirely.
- **allocate_by_rents**: classes holding costs shared by all properties (a management fee
  booked to the parent class). Each account in them is spread over the properties by their
  share of gross rents (line 2a), to the cent, the last property taking the remainder.
- **ignore_classes**: classes to leave out (a property sold before the year).
- `name`, `ein`, `year`, and `line21`, `line22a`, `line22b` (`[{"name", "ein"}]`) if they apply.

Classes that are none of these (your other businesses) are left out. A rental-income account
found in such a class is reported, in case a property is missing from the config.

## 3. Fill

```
../../.venv/bin/python fill_8825.py pl_by_class.csv my_8825.json 8825.pdf
```

You get:

- `8825.pdf`: properties A–D on page 1, E–H on page 2. More than 8 properties: page 2 again
  for each further 4, as `8825_p2-2.pdf`, … (or all in one file with `--flatten`).
- `8825_detail.csv`: every amount behind every box, by property, line and account, with the
  shared costs marked. Use it to check the form, and as the list of **line 17** items for
  Schedule A (Form 8825), which the script doesn't fill.
- A summary per property (rents, expenses, net) and `check:` lines for anything missing
  (type, days, depreciation) or odd (a negative line, the P&L's period not the config's year).

## 8825 tips

- **Whole dollars.** Each box is rounded; 2c, 18, 19 and lines 20a, 20b, 23 are added from the
  rounded boxes so every column foots. Line 23's total can differ from the P&L by a few dollars
  of rounding.
- **Check the totals:** the properties' line 19s should add up to the net income of the
  property classes in the P&L by Class (less anything you ignored, plus depreciation).
- **Which properties belong** (one with no rent, one sold mid-year, a house and shop on one lot
  as one property or two) is a return question: ask your preparer.
- The box map is read from the form's own structure and was checked on **Rev. December 2025**;
  run `--labels` on any other revision.
