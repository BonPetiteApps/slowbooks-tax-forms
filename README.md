# slowbooks-tax-forms

Small helper scripts that take figures from [SlowBooks Pro](https://github.com/VonHoltenCodes/SlowBooks-Pro-2026)
and put them on the government's own tax forms.

| Form | For | Last checked with |
|---|---|---|
| [Form 941](federal/form941/) | Quarterly payroll | SlowBooks Pro 2.34.0, IRS form Rev. March 2026 |
| [Form 940](federal/form940/) | Yearly federal unemployment tax | SlowBooks Pro 2.34.0, IRS form 2026 |
| [W-2 and W-3](federal/formw2/) | Yearly wages: the file SSA, Idaho and Illinois take, and employees' copies | SlowBooks Pro 2.34.0, SSA's 2026 layout, IRS form 2026 |
| [1099-NEC and 1099-MISC](federal/form1099/) | Yearly payments to vendors: the IRS's upload file, and vendors' copies | SlowBooks Pro 2.34.0, IRS forms Rev. December 2026 |
| [Form 8825](federal/form8825/) | Rental real estate (1120-S, 1065) | SlowBooks Pro 2.34.0, IRS form Rev. December 2025 |

The 941, 940 and 8825 come out on the real IRS form, still editable: check it, fix anything by hand,
sign it. W-2s and 1099s come out as a file to upload, plus each person's copies on the IRS form.

> **On a Mac, don't judge or print the editable form in Preview.** Preview ignores how the file
> says each box should look and redraws the boxes itself, so text can be cut off or out of place:
> the second line of an 8825 address, the EIN digits on a 941. The figures in the file are right.
>
> - **To check it,** open it in Firefox, Chrome or Acrobat.
> - **To print or file it,** add `--flatten`. That makes a `-flat.pdf` with the values printed into
>   the page, which looks the same everywhere, Preview included.
> - **If you typed anything into the PDF by hand,** print that PDF from Firefox or Acrobat instead:
>   the `-flat.pdf` is made from your saved files and won't have it.

> **No warranty, no support, not tax advice.** This is one user's project. It is not part of
> SlowBooks Pro, and not written, tested or supported by its maintainers. The scripts copy
> numbers onto a form; whether those are the right numbers for your return is for you and your
> preparer to decide. Check every box.

**Your figures stay with you.** Everything runs on your own computer and is written there. The
scripts read your SlowBooks with an API token you make for them: they only read, never change
anything, never save the token, and send it nowhere but the URL you give. Nothing goes to the
IRS or anyone else.

### The token

One kind does for every form. In SlowBooks Pro 2.34.0 or later, signed in as an administrator:

1. Go to **Settings → Users and security → API Tokens**.
2. Under **Limit to**, choose **Read-only tax preparation**. That sets the role and permissions too.
3. Choose **Create Token** and copy it: SlowBooks shows it once. Paste it when a script asks.

It can't change anything, and it reaches only the reports and tax forms a tax preparer needs: not
Settings, the employee list or pay runs. It does see what's on the W-2s, vendors' tax IDs and your
reports, so **revoke it when you're done**. The scripts need it for a few seconds each time.

**With an older SlowBooks** (2.33.4 to 2.33.6), every form but the 941 still works, with a **read-only** token.
Tick **Can read tax forms** for the W-2s and the 940. The 941 needs 2.34.0. If you can't
update yet, use [the version of these scripts from before that](https://github.com/BonPetiteApps/slowbooks-tax-forms/tree/slowbooks-2.33):
its 941 works with 2.33, and its own README says which token it needs.

## Setup

You need [Python](https://www.python.org/downloads/) 3.10 or later. In this folder, run:

```
./taxform
```

It lists the forms. (On Windows: `py taxform`.) The first time you run a form, it installs the
few packages the scripts need into a private folder here, `.venv`; nothing is added to your
computer's own Python.

Download the blank forms from irs.gov for the year you're filing and put them in `forms/`:
[f941.pdf](https://www.irs.gov/pub/irs-pdf/f941.pdf),
[f940.pdf](https://www.irs.gov/pub/irs-pdf/f940.pdf),
[f8825.pdf](https://www.irs.gov/pub/irs-pdf/f8825.pdf),
[fw2--2026.pdf](https://www.irs.gov/pub/irs-prior/fw2--2026.pdf),
[f1099nec.pdf](https://www.irs.gov/pub/irs-pdf/f1099nec.pdf),
[f1099msc.pdf](https://www.irs.gov/pub/irs-pdf/f1099msc.pdf). (Or point to one anywhere with `--form`;
`--forms` and a folder for 1099s.)

Then follow the form's own README. Each has an `examples/` folder with made-up figures to try.

## Options

[OPTIONS.md](OPTIONS.md) explains every option, which forms have it, and what `--from` and `--company` mean.
To look at a filled form as a picture, `.venv/bin/python common/render.py <pdf> <prefix>` writes a PNG per page.

## Layout, and adding a form

```
taxform              runs a form's script: ./taxform 941 ...
OPTIONS.md           every option, for every form
common/              shared: PDF filling, reading SlowBooks, the filing folders
federal/<form>/      one folder per form
states/<state>/      a state's part: its W-2 records
states/_template/    a start for another state's (untested)
forms/               the blank PDFs you download (not in the repository)
filings/             your quarters and years (not in the repository: back it up)
```

Each form's folder has the script, a README and made-up examples. To add
**your state's records to the W-2 file**, start from [states/README.md](states/README.md). For another
form, copy the closest folder, change the box map, and add it to the list in `taxform`. Three rules:

1. **From outside SlowBooks only:** its API, read-only, or export files; never its code or database.
   Ask for as little as the form needs, and keep only what shows where each line came from.
2. **Made-up data only** in examples and tests.
3. **Your company's details are settings,** in a file you write, not in the code.

`.gitignore` leaves out `filings/` and every PDF, CSV and JSON except the examples, so your own
figures aren't committed by accident.

## License

[MIT](LICENSE). SlowBooks Pro has its own license.
