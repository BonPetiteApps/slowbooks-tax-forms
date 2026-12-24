# Form 941 (quarterly payroll)

Fills the IRS Form 941 from SlowBooks Pro's payroll figures.

> **No warranty, not tax advice.** See the [main README](../../README.md) for that, setup and the common options.
> Do the main README's setup first, then run the commands below **from the main folder**
> (the one with `taxform` in it).

## Try it first, with made-up figures

```
./taxform 941 federal/form941/examples/941-2026-Q1
```

Open `941-2026-Q1.pdf` and `941-2026-Q1-worksheet.txt` in that folder. Then do the same with
your own figures:

## 1. Make a token in SlowBooks

Signed in as an administrator: **Settings → Users and security → API Tokens**. Make one with
the role **bookkeeper** and tick **Can run payroll**. Copy it: SlowBooks shows it once.

**That token can do more than this script needs:** it could also change your daily books and
payroll. SlowBooks 2.33.4's **Can read tax forms** isn't enough here yet, because the 941 figures
don't have line 16's tax by month, so the script reads the pay runs for it. SlowBooks is adding the
months to its 941, and this will change once they're released. What the script does about it:

- It only ever reads: the 941 figures, the pay runs and the version number. It never asks for
  Settings or the employee list.
- It asks for the token at a hidden prompt, uses it, and forgets it. It isn't saved or shown.
- It sends it only to the URL you give, and refuses plain `http` to any other computer.

**Revoke the token when it's done.** You only need one for a few seconds each quarter; make a
new one next time.

## 2. Read the quarter

With your SlowBooks URL ([what's that?](../../OPTIONS.md#--from-which-slowbooks)), year and quarter:

```
./taxform 941 2027-Q1 --from http://localhost:3001
```

Paste the token when asked (nothing shows as you paste). It makes a folder,
`filings/941-2027-Q1`:

| File | What |
|---|---|
| `inputs.json` | Yours to fill in (next step) |
| `slowbooks.json` | What was read: the 941 figures, and total taxes for each pay run |
| `941-2027-Q1.pdf` | The form, still editable |
| `941-2027-Q1-worksheet.txt` | Every line, what's on the form, and where it came from |
| `f941-blank.pdf` | The blank form it was filled on |

**No employee's name or pay is saved.** The pay runs are read to work out lines 1 and 16, and
only each run's total taxes are kept. (If a run paid just one person, that total is theirs.)

To keep your filings somewhere else, give a folder with the quarter in its name instead:
`./taxform 941 ~/Taxes/941-2027-Q1 --from ...`

## 3. Add what the figures don't have

Open `inputs.json` in that folder. Everything is optional: leave what you don't need as `""`, or
take it out. A new quarter starts from the last one's, without its deposits, overpayment and
lines. Here is [a filled-in example](examples/941-2026-Q1/inputs.json).

| Setting | What |
|---|---|
| `deposits` | What you deposited for the quarter (line 13). Lines 14 and 15 follow from it. |
| `deposit_schedule` | `"small"` (line 12 under $2,500 this quarter *or* last), `"monthly"` or `"semiweekly"`: the line 16 box. |
| `overpayment` | `"apply"` (default) or `"refund"`: the line 15b box, only if you deposited more than line 12. |
| `trade_name` | If different from the company name. |
| `company` | `name`, `address`, `city`, `state`, `zip`, `phone`, `ein`. |
| `signer` | `name`, `title`, `phone`. The phone is the company's unless you give one. |
| `designee` | `name`, `phone`, `pin` (5 digits). Without it, the form says "No". |
| `lines` | Replaces a line, e.g. `{"1": 2, "8": "12.34", "16m1": "469.90"}`: the line's number and the whole amount, dollars and cents together. |

**To see what each box is called**, make a labels copy of the form:

```
./taxform 941 --labels labels.pdf
```

| It shows | Meaning |
|---|---|
| `9 $$` . `$$` | Line `9`: set it under `lines` |
| `signer.name` | `name` in the `signer` group (`state`, `zip`, `ein` are in `company`, `pin` in `designee`) |
| `++` | Worked out for you, can't be replaced (lines 12, 14, 15, the line 16 total, the voucher) |
| Blank | Not filled by this script: type it into the finished PDF |

A ticked box is one the script can tick; it doesn't mean yours will be.

## 4. Fill it again

```
./taxform 941 2027-Q1
```

Without `--from` it doesn't contact SlowBooks: it uses what was saved, so it needs no token and
gives the same figures even if the books have changed since. Do this as often as you like.

Read every `check:` line (they're in the worksheet too). They warn about guesses (deposit
schedule), missing inputs, anything in `inputs.json` that wasn't used, arithmetic that doesn't
add up, monthly liabilities that don't total line 12, and a form year that doesn't match.

The PDF is still a form you can type in. Do that last: a new run starts over. (The PDF and
worksheet before it are kept as `...-previous`, one back only; so is `slowbooks.json` when you
read again.) With `--flatten` you get a separate `...-flat.pdf`, made from the files, without
anything you typed into the other PDF.

**Keep the folder** with your tax records. It has what's needed to fill the form again and to
answer "where did this number come from?" later.

## 941 tips

- **Use the right year's form.** The 941 says its year ("941 for 2026") and is revised often,
  sometimes mid-year. The script warns when the form's year and the figures' year differ.
- **Line 1 (employee count):** the IRS counts employees paid for the pay period that
  *includes the 12th* of the quarter's third month (Mar 12, Jun 12, Sep 12, Dec 12). SlowBooks
  counts everyone paid in the quarter. This script counts it the IRS's way from the pay runs
  and says so when the two differ. To set it yourself: `"lines": {"1": n}`.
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
- **Each folder keeps its own blank form,** so filling an old quarter again uses the form it was
  first filled on, even after you download a newer one. To change it, use `--form`.
- **A SlowBooks with several companies:** add [`--company`](../../OPTIONS.md#--company-which-company-in-it).
- The box map was made for **Rev. March 2026**; the script warns on another revision.
  To update the map in `fill_941.py`, run `./taxform 941 --fields fields.pdf`: every box shows its
  key in the map, or in brackets the IRS's own field name if it isn't mapped.

## Test

In this folder: `../../.venv/bin/python -m unittest` (made-up figures only).
