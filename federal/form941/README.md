# Form 941 (quarterly payroll)

Fills the IRS Form 941 from SlowBooks Pro's payroll figures.

> **No warranty, not tax advice.** See the [main README](../../README.md) for that, setup and the common options.
> Do the main README's setup first, then run the commands below **from this folder**. They use the
> Python that setup installed (`../../.venv/bin/python`; on Windows, `..\..\.venv\Scripts\python`).

## Try it first, with made-up figures

```
../../.venv/bin/python gather_941.py try.json examples/941-figures.example.json examples/payroll.example.json examples/settings.example.json
../../.venv/bin/python fill_941.py try.json try_941.pdf --inputs examples/941-inputs.example.json
```

Open `try_941.pdf`. Then do the same with your own figures:

## 1. Save three pages from SlowBooks

Print the addresses for your install, year and quarter:

```
../../.venv/bin/python gather_941.py --urls http://localhost:3001 2027 1
```

Signed in to SlowBooks as an administrator, open each one and save it as a `.json` file (any name):

| Page | What it gives |
|---|---|
| `/api/tax-forms/941` | The quarter's figures (required) |
| `/api/payroll` | Line 1 (employees paid for the pay period including the 12th) and line 16 (liability by month) |
| `/api/settings` | Company name, address and EIN |

Then put them together, in any order:

```
../../.venv/bin/python gather_941.py q1.json figures.json payroll.json settings.json
```

The script only reads those files. It never contacts SlowBooks, so it needs no password or API
token and can't change your books. **The payroll file lists everyone's pay: delete it when
you're done.** `q1.json` has totals and the company's details, but no employee's name or pay.

## 2. Fill in what SlowBooks doesn't know

Copy `examples/941-inputs.example.json` and set:

- `deposits`: what you deposited for the quarter (line 13). Lines 14/15 follow from it.
- `deposit_schedule`: `"small"` (line 12 under $2,500 this quarter *or* last), `"monthly"`
  or `"semiweekly"`.
- `overpayment`: `"apply"` or `"refund"` (only if line 13 > line 12).
- `signer_name`, `signer_title`, `signer_phone`, `trade_name`.
- `designee`: `{"name": ..., "phone": ..., "pin": "12345"}`, or `null` for "No".
- `company`: any of `name`, `address`, `city`, `state`, `zip`, `ein` (overrides Settings).
- `lines`: override a line, e.g. `{"1": 2, "8": "12.34", "16m1": "469.90"}`. Give the line's
  number and the whole amount. (On a `--labels` copy, `8$` and `8c` are the dollars and cents
  boxes of line `8`; a name in brackets, like `[f1_57[0]]`, is a box this script doesn't fill.)
  Lines 12 to 15 are always worked out: change `deposits` to change 13, 14 and 15. A `check:`
  line names anything in the file that wasn't used.

## 3. Fill

```
../../.venv/bin/python fill_941.py q1.json q1_941.pdf --inputs my_inputs.json
```

Read every `check:` line. It warns about guesses (deposit schedule), missing inputs (deposits,
city/ZIP, EIN), arithmetic that doesn't add up, monthly liabilities that don't total line 12,
and a form year that doesn't match the quarter.

## 941 tips

- **Use the right year's form.** The 941 says its year ("941 for 2026") and is revised often,
  sometimes mid-year. The script warns when the form's year and the figures' year differ.
- **Line 1 (employee count):** the IRS counts employees paid for the pay period that
  *includes the 12th* of the quarter's third month (Mar 12, Jun 12, Sep 12, Dec 12). SlowBooks
  counts everyone paid in the quarter. `gather_941.py` counts it the IRS's way from the pay runs
  and says so when the two differ. To set it yourself: `"lines": {"1": n}`.
- **Company address:** keep street, city, state and ZIP in their own fields in SlowBooks
  Settings; if city and ZIP are typed into the address line, they land in the street box.
- **Overrides:** a line under `lines` replaces SlowBooks' figure. Overriding a part (say 5a)
  doesn't recompute 5e or 6; the script warns that the parts don't add up, so override those
  too. Line 10 is recomputed unless overridden; lines 12, 14 and 15 always are.
- **Monthly liabilities** (line 16) come from paycheck pay dates. Payroll *openings* (balances
  brought in mid-year) count toward the quarter but can't be split by month; set `16m1`–`16m3`.
- **How entries are written**, per the 941 instructions ("Completing and Filing"): Courier 10;
  no dollar signs; commas optional; cents always shown; zero fields left blank except lines 1,
  2 and 12; negatives with a minus sign; name and EIN on every page (page 2 and the voucher too).
- **Not produced:** Schedule B (semiweekly depositors), Form 8974 (line 11), Part 3, the paid
  preparer block, the direct-deposit refund boxes (15c–15e).
- The box map was made for **Rev. March 2026**; the script warns on another revision.

## Test

`../../.venv/bin/python -m unittest` (made-up figures only).
