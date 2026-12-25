# Form 940 (yearly federal unemployment tax)

Fills the IRS Form 940 from SlowBooks Pro's payroll figures.

> **No warranty, not tax advice.** See the [main README](../../README.md) for that, setup and the common options.
> Do the main README's setup first, then run the commands below **from the main folder**
> (the one with `taxform` in it).

The 940 for 2026 is due **February 1, 2027**, or February 10 if you deposited all of the tax on time.

## Try it first, with made-up figures

```
./taxform 940 federal/form940/examples/940-2026
```

Open `940-2026.pdf` and `940-2026-worksheet.txt` in that folder. Then do the same with your own figures:

## 1. Read the year

Make a token in SlowBooks as an administrator, under **Settings → Users and security → API Tokens**:
role **read-only**, with **Can read tax forms** ticked (SlowBooks 2.33.4 or later). It's the same kind
the W-2s need, so one token does for both. Revoke it when you're done.

With your SlowBooks URL ([what's that?](../../OPTIONS.md#--from-which-slowbooks)):

```
./taxform 940 2026 --from http://localhost:3001
```

It makes a folder, `filings/940-2026`:

| File | What |
|---|---|
| `inputs.json` | Yours to fill in (next step) |
| `slowbooks.json` | What was read: the 940 figures and each quarter's tax |
| `940-2026.pdf` | The form, still editable |
| `940-2026-worksheet.txt` | Every line, what's on the form, and where it came from |
| `f940-blank.pdf` | The blank form it was filled on |

**No employee's name or pay is saved.** The W-2s are read to tell line 4 from line 5, and only two
totals are kept. (If you have just one employee, those totals are theirs.)

## 2. Add what the figures don't have

Open `inputs.json`. Leave what you don't need as `""`, or take it out. A new year starts from the last
one's, or from your newest 941's company and signer. Here is
[a filled-in example](examples/940-2026/inputs.json).

| Setting | What |
|---|---|
| `deposits` | What you deposited for the year (line 13), with any overpayment brought from last year. |
| `state_unemployment` | `states`, like `["ID"]`: where you pay state unemployment tax. And `covers`: **see below.** |
| `exempt` | Only if line 4 has an amount, what it was: any of `"fringe"` (health insurance too), `"group_life"`, `"retirement"`, `"dependent_care"`, `"other"`. |
| `overpayment` | `"apply"` (default) or `"refund"`, if you deposited too much. |
| `return_type` | Only if it applies: any of `"amended"`, `"successor"`, `"no_payments"`, `"final"`. |
| `company` | `name`, `address`, `address2` (suite), `city`, `state`, `zip`, `phone`, `ein`. |
| `trade_name` | If different from the company name. |
| `signer` | `name`, `title`, `phone`. The phone is the company's unless you give one. |
| `designee` | `name`, `phone`, `pin` (5 digits). Without it, the form says "No". |
| `lines` | Replaces a line, e.g. `{"4": "1200.00"}`: 3, 4, 5, 10, 11, 16a, 16b or 16c. The rest are worked out. |

`./taxform 940 --labels labels.pdf` makes a copy of the form showing what to call each box. `++` means
it's worked out.

### Does state unemployment tax cover everyone?

The federal tax is really 6.0%. You pay 0.6% because of a credit for state unemployment tax, so
**wages your state doesn't tax can owe ten times as much.** Company officers are left out in some
states, or can choose to be. SlowBooks doesn't know, so set `covers`:

| `covers` | When |
|---|---|
| `"all"` | Your state's tax covers all the wages on line 7. A state rate of 0% still counts as covered. |
| `"none"` | It covers none of them, for example when the officers are the only employees. That's line 9. |
| `"some"` | It covers some of them. That's line 10, which has its own worksheet in the IRS instructions. |

For `"some"`, or if you paid any state unemployment tax after the 940's due date, the script works out
that worksheet from:

```
"state_unemployment": {
  "states": ["ID"],
  "covers": "some",
  "paid_on_time": "122.00",
  "paid_late": "",
  "rates": [{"rate": "1%", "wages": "12200.00"}]
}
```

`paid_on_time` and `paid_late` are the state unemployment tax you paid for the year, before and after
the 940's due date, without penalties, interest or anything taken from employees' pay. Leave out separate
taxes on the state's form, such as an administrative or training tax. `rates` has each rate the state
gave you during the year and the state taxable wages at that rate.

## 3. Fill it again

```
./taxform 940 2026
```

Without `--from` it doesn't contact SlowBooks; do it as often as you like. Read every `check:` line
(they're in the worksheet too). Sign page 2.

## Tips

- **Lines 4 and 5:** SlowBooks has them as one figure, "exempt". The script tells them apart with
  each W-2's Medicare wages, which are nearly always the same as the wages this tax counts. When they
  don't match, it puts everything on line 5 and says so. The tax is the same either way.
- **Benefits you pay that aren't in SlowBooks' payroll,** such as health insurance or a 401(k) match:
  the IRS wants them on line 3 and again on line 4. Add them to both under `lines`. The tax doesn't change.
- **Line 8** is line 7 x 0.006, as the form says. The paychecks' own tax can differ by a few cents.
- **Part 5, by quarter,** is only for a line 12 over $500. The fourth quarter takes the rounding, as the
  instructions say.
- **Paying:** the IRS wants it paid electronically where possible, and then you don't send the voucher
  on page 3. It's filled in only when you owe $1 to $500. Over $500 has to be deposited.
- **Not produced: Schedule A,** which you need if you pay unemployment tax in more than one state, or
  in a state with a credit reduction (for 2026, only California). The script ticks the box and tells you.
  Also not produced: the direct deposit boxes (15c to 15e), Schedule R and the paid preparer block.
- **The figures are in black Courier 12,** which the IRS asks for, smaller where a box is too narrow.
- **The form changes every year.** This one is for 2026; the script warns about any other.

## Test

In this folder: `../../.venv/bin/python -m unittest` (made-up figures only). Two of the tests are the
instructions' own examples.
