# 1099-NEC and 1099-MISC (yearly payments to vendors)

Makes these from SlowBooks Pro's vendor payments:

- **The upload file** for the IRS's free [IRIS](https://www.irs.gov/iris) portal, in the IRS's own template.
- **Each vendor's copy** (Copy B, with the instructions) on the IRS's own form.
- **If you file on paper:** Copy A and Form 1096 as text only, to print on the IRS's red forms.

> **No warranty, not tax advice.** See the [main README](../../README.md) for that and setup.
> Do its setup first, then run the commands below **from the main folder** (the one with
> `taxform` in it).
>
> **The IRS hasn't tested or approved this script, and IRIS has no test mode for uploads.** The
> portal shows you every form before you submit: check each one there.

## Before January

- **Apply for an IRIS Transmitter Control Code (TCC).** An IRIS sign-in isn't enough, and the IRS
  allows itself up to 45 days.
- **Ask on that application for the Combined Federal/State program,** if you want the IRS to pass
  your 1099s on to your state. If the box isn't marked there, the IRS doesn't forward them.
- **Download the blank forms** into `forms/`: [f1099nec.pdf](https://www.irs.gov/pub/irs-pdf/f1099nec.pdf),
  [f1099msc.pdf](https://www.irs.gov/pub/irs-pdf/f1099msc.pdf).

**What's due for 2026:** 1099-NEC to vendors and the IRS by **February 1, 2027**. 1099-MISC to
vendors by February 1 (February 16 with box 8 or 10), and to the IRS by March 31 online.

**New for 2026:** most payments now need a form at **$2,000**, not $600. Attorneys' settlement money
(MISC box 10) is still $600 and royalties $10. The forms have a new layout too.

## Try it first, with made-up figures

```
./taxform 1099 federal/form1099/examples/1099-2026
```

Look at `1099-2026-worksheet.txt` and the PDFs in `copies` there.

## 1. Read the year

Make a token in SlowBooks as an administrator, under **Settings → Users and security → API Tokens**,
with the role **read-only**. Then, with your SlowBooks URL ([what's that?](../../OPTIONS.md#--from-which-slowbooks)):

```
./taxform 1099 2026 --from http://localhost:3001
```

It makes a folder, `filings/1099-2026`. **It has vendors' full tax IDs in it**, some of them Social
Security numbers: only your user can open it. Don't put it in a shared folder.

| File | What |
|---|---|
| `inputs.json` | Yours to fill in (next step) |
| `slowbooks.json` | What was read: 1099 vendors, and other vendors paid $2,000 or more |
| `1099-2026-worksheet.txt` | Who gets a form, who doesn't, what's needed and what to look at |
| `copies/` | A PDF for each vendor, with only the last four digits of their tax ID |

**What counts:** SlowBooks' 1099 Summary. It leaves out payments by credit card, which the card
company reports. **Use SlowBooks 2.33.5 or later:** earlier versions count some card payments, or miss
what you paid a vendor ahead of their bills. The script knows which version it read and warns you.

**What doesn't count but may need to:** payments entered on **Enter Expenses**. The script shows what each
vendor was paid from each account when that's more than SlowBooks counts, and points these out.

## 2. Add what SlowBooks doesn't have

Open `inputs.json`. Here is [a filled-in example](examples/1099-2026/inputs.json).

| Setting | What |
|---|---|
| `company` | `name`, `address`, `address2` (suite), `city`, `state`, `zip`, `ein`. Copied from your W-2 folder if you have one. |
| `contact` | `name`, `phone`, `email`. The phone is printed on each 1099. |
| `combined_states` | `["ID"]` to have the IRS send them to Idaho. Only if your TCC has the program. |
| `state_accounts` | `{"ID": "000123456"}`, only if you held back state tax |
| `vendors` | By SlowBooks' vendor number: see below |

**For each vendor that needs it:**

- `box`: **every MISC vendor needs this**, because SlowBooks only says "MISC". `"MISC 1"` rents,
  `"MISC 10"` settlement money to an attorney, and so on. (An attorney's fees go on `"NEC 1a"`.)
- `amounts`: to split a vendor's payments, or use other figures:
  `{"NEC": {"1a": "6000"}, "MISC": {"1": "2450.25"}}`. Box 4 is income tax you held back.
- `skip`: `true` leaves them out (a corporation, say).
- `name` and `name2`, or `first`, `middle`, `last` and `suffix`: as on their W-9. For a Social
  Security number the IRS wants the person's name, not the business's.
- `address`, `address2`, `city`, `state`, `zip`, `tax_id`: to replace what SlowBooks has.
- `tin_type`: `"EIN"` or `"SSN"`, if the tax ID has no dashes in SlowBooks.
- `state_tax`: `{"state": "ID", "withheld": "100", "income": "8450.25"}`.

**A vendor who isn't in SlowBooks,** for a year partly kept somewhere else: add them under any name of
your own, with everything above plus `who` and `amounts`.

## 3. Check it

```
./taxform 1099 2026
```

Without `--from` it doesn't contact SlowBooks; do it as often as you like. Work through every
`needed:` and `check:` line. It looks for missing or impossible tax IDs, two vendors with one tax ID,
vendors you paid $2,000 or more but never marked for a 1099, and anything longer than IRIS takes.

## 4. File it

1. Sign in to IRIS, choose **Upload CSV with Form Data**, and download the template for each form.
   Save them in `forms/` as `iris-nec-2026.csv` and `iris-misc-2026.csv`, **without opening them in a
   spreadsheet**, which changes ZIP codes and tax IDs.
2. Run:

   ```
   ./taxform 1099 2026 --iris
   ```

   It writes `iris-nec-2026.csv` and `iris-misc-2026.csv` in your folder, up to 100 forms each.
3. Upload them, check every form on the screen, and submit.
4. Send vendors their copies.

It puts each value under the template's column of that name. If a value has no column, or a box's
column has a different meaning, it stops and writes nothing.

**Idaho:** either the Combined program above or the same files to
[TAP](https://tax.idaho.gov/gotoTAP), **never both**: Idaho counts them twice.

## On paper instead

Only if you have **fewer than 10** information returns in all, W-2s included.

- **You need the IRS's red forms for 2026.** Order them free at [irs.gov/orderforms](https://www.irs.gov/orderforms).
  Copy A printed from the PDF isn't accepted: a machine reads the red ones.
- **Forms left from earlier years won't work.** The boxes moved for 2026, there are now two to a page
  instead of three, and the IRS says not to use an earlier year's form.

```
./taxform 1099 2026 --preprinted
```

It writes PDFs in `preprinted/` with only the text: Copy A, two to a page, and a Form 1096 for each
kind (download [f1096.pdf](https://www.irs.gov/pub/irs-pdf/f1096.pdf) first).

**Print one on plain paper first,** at 100% ("Actual size", not "Fit"), and hold it against a red form.
If it's off, move it with `--nudge RIGHT,DOWN`, in inches: `--nudge 0.05,0.03`. For left or up, write
`--nudge=-0.05,-0.03`.

## Tips

- **The layout and amounts are for 2026.** For another year the script won't write the IRS file.
- **Not handled:** cash tips, direct sales of $5,000, foreign vendors, corrections, and other 1099s
  (INT, DIV). IRIS lets you type those in.

## Test

In this folder: `../../.venv/bin/python -m unittest` (made-up figures only).
