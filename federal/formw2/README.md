# W-2 and W-3 (yearly wages)

Makes two things from SlowBooks Pro's W-2 figures:

- **The wage file** (SSA calls it EFW2) that you upload to the Social Security Administration.
  The W-3 comes with it. With Idaho wages it also has Idaho's records, Form 967 included, so the
  same file goes to Idaho.
- **Each employee's copies** (B, C and 2, with the IRS's instructions), on the IRS's own form.
  SlowBooks' own W-2 PDF is a statement of the figures, not the IRS form.

> **No warranty, not tax advice.** See the [main README](../../README.md) for that and setup.
> Do its setup first, then run the commands below **from the main folder** (the one with
> `taxform` in it).
>
> **SSA hasn't tested or approved this script.** Run every file through SSA's free checker,
> AccuWage Online, before you upload it.

For four or five employees you can also type the W-2s into SSA's site by hand. It's free too.

## Before January

- **Register with SSA's [Business Services Online](https://www.ssa.gov/bso)** (BSO). The IRS says to
  allow at least two weeks. The file needs your 8-character BSO User ID; it stands as your signature.
- **Idaho:** you need your 9-digit withholding account number and access to
  [TAP](https://tax.idaho.gov/gotoTAP).
- **Illinois:** you need your withholding account number, and to
  [register as a W-2 transmitter](https://tax.illinois.gov/programs/electronicservices/electronicw2.html)
  at least one business day before you send a file.
- **Download the W-2 for the right year** into `forms/`:
  [fw2--2026.pdf](https://www.irs.gov/pub/irs-prior/fw2--2026.pdf). The one on the IRS's main W-2
  page is already next year's.

2026 W-2s are due to employees and to SSA by **February 1, 2027**. Check Idaho's date in its guide.

## Try it first, with made-up figures

```
./taxform w2 federal/formw2/examples/w2-2026
```

Look at `w2-2026-worksheet.txt` and the PDFs in `copies` there. Add `--wage-file` to make the file
too: press Return when it asks for each SSN.

## 1. Read the year

[Make a read-only tax preparation token](../../README.md#the-token) in SlowBooks.
Revoke it as soon as the figures are read. The script only reads.

With your SlowBooks URL ([what's that?](../../OPTIONS.md#--from-which-slowbooks)):

```
./taxform w2 2026 --from http://localhost:3001
```

It makes a folder, `filings/w2-2026`:

| File | What |
|---|---|
| `inputs.json` | Yours to fill in (next step) |
| `slowbooks.json` | What was read: each W-2, with name, address and the last four of the SSN |
| `w2-2026-worksheet.txt` | Every box for every employee, what's still needed and what to look at |
| `copies/` | A PDF for each employee |
| `fw2-blank.pdf` | The blank form the copies were made on |

## 2. Add what SlowBooks doesn't have

Open `inputs.json`. Here is [a filled-in example](examples/w2-2026/inputs.json).

| Setting | What |
|---|---|
| `bso_user_id` | Your BSO User ID. Not the password: nothing here ever needs that. |
| `company` | `name`, `address`, `address2` (suite), `city`, `state`, `zip`, `ein`, as on your 941s. |
| `contact` | `name`, `phone`, `email`. SSA writes here if the file has a problem. |
| `kind_of_employer` | `"N"` unless you're a government or a 501(c) organization, as on the W-3. |
| `states` | A group for each state with a folder in [states/](../../states/). For Idaho, `account`, `filing_cycle` (`M`, `B` semimonthly, `Q` or `Y`) and `payments`: what you paid Idaho for the year's withholding. For Illinois, `account`. |
| `employees` | By SlowBooks' employee number, started for you: see below. |

Only if they apply: `employment_code` (`"F"` if you file Form 944, `"A"` for 943), `closing` (`true`
if these are the company's last W-2s), `employer_pin`, `resubmission_wfid`.

**For each employee:**

- `middle` and `suffix`, if they're on the Social Security card. SlowBooks has no field for them.
- `first`, `last`, `address`, `address2`, `city`, `state` or `zip`, to replace what SlowBooks has. The
  file has room for 22 characters of street address.
- `work_state`, only if the script asks which state they were paid in, e.g. `"ID"`.
- `boxes`: amounts SlowBooks doesn't have, or to replace one it does, e.g. `{"12TT": "150.25"}`.

The names are the box numbers printed on the W-2, so there's no `--labels` as on the 941:

| Under `boxes` | |
|---|---|
| `"1"` to `"8"`, `"10"`, `"11"` | That box. `"11-457"` for a section 457 plan. |
| `"12D"`, `"12W"`, `"12TT"` ... | Box 12, with its code |
| `"retirement"`, `"statutory"`, `"sick_pay"` | `true` ticks it in box 13 |
| `"14a"` | `{"Union dues": "120.00"}` |
| `"14b"` | The occupation code for cash tips |
| `"ID16"`, `"ID17"` | A state's wages and tax |

**New for 2026, and not in SlowBooks' figures:** qualified overtime (`12TT`, only the "half" of
time-and-a-half, and only overtime federal law requires), cash tips (`12TP`, with `14b`) and employer
contributions to Trump accounts (`12TA`). If anyone worked overtime, look at `12TT`.

**An S corporation** that pays health insurance for a shareholder with more than 2% has to add it to
their box 1. SlowBooks' payroll does that if it's set up there as a benefit. Check that yours is there.

## 3. Check it

```
./taxform w2 2026
```

Without `--from` it doesn't contact SlowBooks; do it as often as you like. Work through every
`needed:` and `check:` line. Besides what's missing, it checks what SSA rejects files for, each tax
against its wages, and the W-2s against SlowBooks' W-3 and the year's four 941s.

## 4. Make the wage file

```
./taxform w2 2026 --wage-file
```

It asks for each employee's Social Security number at a hidden prompt, and compares the last four
digits with SlowBooks. SlowBooks never gives a token the full number, by design.

> **`w2-2026-efw2.txt` has everyone's full SSN.** Only your user can open it. Don't email it or put it
> in a shared folder. The numbers aren't saved anywhere else.

1. Test it in **AccuWage Online**, inside BSO.
2. Upload it to **BSO**.
3. Send the same file to your state: **Idaho's TAP**, or
   [Illinois' transmission program](https://tax.illinois.gov/programs/electronicservices/electronicw2.html).
   SSA ignores the state's records.
4. Give employees their copies.

**Print the copies double-sided,** flipped on the long edge, so each has its instructions on the back.
The IRS prints two W-2s to a page, for two employees; these leave the lower half white so nobody
thinks they have a second one. Cut it off or leave it.

The figures are in black Courier 10, smaller where a box is too narrow. `--font form` uses the form's
own font, a small blue one.

They show only the last four digits of the SSN, which the IRS allows on employees' copies.

## Tips

- **The layout changes every year.** This one is for 2026: SSA's version of December 7, 2026. For
  another year the script won't write the file.
- **Idaho's records follow its guide of October 2025,** for 2025 W-2s. Check for a newer one:
  [EPB00668](https://tax.idaho.gov/document-mngr/pubs_epb00668/).
- **Idaho takes whole dollars.** Form 967's penalty and interest are left at zero; Idaho bills them.
- **Illinois' records follow IDR-986 of October 2026, and nobody has sent a file with them yet.** Send a test
  first: Illinois gives you a separate password for that. Its guide doesn't say how to write the account
  number, so if the test is refused, try it with and without the 3-digit sequence number. You haven't
  filed until Illinois' acknowledgement says "Accepted", and you have to go and get that yourself.
- **Other states:** the copies show every state's wages, but the file has records only for states with a
  folder in [states/](../../states/), Idaho and Illinois so far. That page says how to add yours.
- **Two of those states or more:** each gets its own file (`w2-2026-efw2-ID.txt`), and
  `w2-2026-efw2.txt` is SSA's alone. Every file has all the employees.
- **States with no income tax** (Washington, for one): there's nothing to file there with W-2s.
- **Which state, when there's only one?** SlowBooks' W-2 doesn't say, and an employee's work state may
  have changed since. `--from` looks up which state their paychecks were in. When it can't tell, it
  asks you to put `work_state` under that employee in `inputs.json`.
- **Not handled:** corrections (W-2c), addresses outside the US, territories, household and railroad
  employers, sick pay paid by an insurer.

## Test

In this folder: `../../.venv/bin/python -m unittest` (made-up figures only).
