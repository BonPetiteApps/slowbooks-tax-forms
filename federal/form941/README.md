# Form 941 (quarterly payroll)

Fills the IRS Form 941 from SlowBooks Pro's payroll figures.

> **No warranty, not tax advice.** See the [main README](../../README.md) for that, setup and the common options.
> Do the main README's setup first, then run the commands below **from this folder**. They use the
> Python that setup installed (`../../.venv/bin/python`; on Windows, `..\..\.venv\Scripts\python`).

## Try it first, with made-up figures

```
../../.venv/bin/python form941.py examples
```

Open `examples/941-2026-Q1.pdf`. Then do the same with your own figures:

## 1. Make a folder for the quarter and save three pages into it

Any name will do, say `2027-Q1`. Print the addresses for your install, year and quarter:

```
../../.venv/bin/python form941.py --urls http://localhost:3001 2027 1
```

Signed in to SlowBooks as an administrator, open each one and save it in the folder as a
`.json` file. The file names don't matter: the script knows each page by what's in it.

| Page | What it gives |
|---|---|
| `/api/tax-forms/941` | The quarter's figures (required) |
| `/api/payroll` | Line 1 (employees paid for the pay period including the 12th) and line 16 (liability by month) |
| `/api/settings` | Company name, address and EIN |

The script only reads those files. It never contacts SlowBooks, so it needs no password or API
token and can't change your books. **The payroll file lists everyone's pay: delete it when
you're done.**

## 2. Add what SlowBooks doesn't know

Save a file like this in the same folder, as `inputs.json`:

```json
{
  "deposits": "3582.39",
  "deposit_schedule": "monthly",
  "signer": {
    "name": "Your Name",
    "title": "President",
    "phone": "208-555-0100"
  }
}
```

Everything is optional: leave out what you don't need (`null` means the same). To see it all in
use, look at [examples/inputs.example.json](examples/inputs.example.json), but don't start from
a copy of it: its made-up company and line amounts would replace yours.

| Setting | What |
|---|---|
| `deposits` | What you deposited for the quarter (line 13). Lines 14 and 15 follow from it. |
| `deposit_schedule` | `"small"` (line 12 under $2,500 this quarter *or* last), `"monthly"` or `"semiweekly"`: the line 16 box. |
| `overpayment` | `"apply"` (default) or `"refund"`: the line 15b box, only if you deposited more than line 12. |
| `trade_name` | If different from the company name. |
| `signer` | `name`, `title`, `phone`. The phone is the company's unless you give one. |
| `designee` | `name`, `phone`, `pin` (5 digits). Without it, the form says "No". |
| `company` | Replaces what SlowBooks' Settings say, one item at a time (below). |
| `lines` | Replaces a line, e.g. `{"1": 2, "8": "12.34", "16m1": "469.90"}`: the line's number and the whole amount, dollars and cents together. |

| `company` item | From this SlowBooks setting |
|---|---|
| `name` | `company_name` |
| `address` | `company_address1` |
| `city`, `state`, `zip` | `company_city`, `company_state`, `company_zip` |
| `phone` | `company_phone` |
| `ein` | `company_tax_id` |

**To see what each box is called**, make a labels copy of the form:

```
../../.venv/bin/python form941.py --labels labels.pdf
```

| It shows | Meaning |
|---|---|
| `9 $$` . `$$` | Line `9`: set it under `lines` |
| `signer.name` | `name` in the `signer` group (`state`, `zip`, `ein` are in `company`, `pin` in `designee`) |
| `++` | Worked out for you, can't be replaced (lines 12, 14, 15, the line 16 total, the voucher) |
| Blank | Not filled by this script: type it into the finished PDF |

A ticked box is one the script can tick; it doesn't mean yours will be.

## 3. Fill

```
../../.venv/bin/python form941.py 2027-Q1
```

That writes `941-2027-Q1.pdf` into the folder. Read every `check:` line. They warn about guesses
(deposit schedule), missing inputs (deposits, city/ZIP, EIN), anything in your inputs file that
wasn't used, arithmetic that doesn't add up, monthly liabilities that don't total line 12, and a
form year that doesn't match the quarter.

To change something, edit `inputs.json` and run it again. The PDF is also still a form you can
type in; do that last, because a new run starts over. (The PDF before it is kept as
`941-2027-Q1-previous.pdf`, one back only.) With `--flatten` you get a separate
`941-2027-Q1-flat.pdf`, made from the files, without anything you typed into the other PDF.

**Next quarter:** make a new folder and copy `inputs.json` into it. Change `deposits`, and look
over `lines` if you used it. The last lines printed show line 12, the deposits and what's due,
so an old figure is easier to spot.

## 941 tips

- **Use the right year's form.** The 941 says its year ("941 for 2026") and is revised often,
  sometimes mid-year. The script warns when the form's year and the figures' year differ.
- **Line 1 (employee count):** the IRS counts employees paid for the pay period that
  *includes the 12th* of the quarter's third month (Mar 12, Jun 12, Sep 12, Dec 12). SlowBooks
  counts everyone paid in the quarter. This script counts it the IRS's way from the pay runs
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
  To update the map in `fill_941.py`, run `form941.py --fields fields.pdf`: every box shows its
  key in the map, or in brackets the IRS's own field name if it isn't mapped.

## Test

`../../.venv/bin/python -m unittest` (made-up figures only).
