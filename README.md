# slowbooks-tax-forms

Small helper scripts that take figures from [SlowBooks Pro](https://github.com/VonHoltenCodes/SlowBooks-Pro-2026)
and put them on the government's own tax forms.

| Form | For | Last checked with |
|---|---|---|
| [Form 941](federal/form941/) | Quarterly payroll | SlowBooks Pro 2.33.2, IRS form Rev. March 2026 |
| [Form 8825](federal/form8825/) | Rental real estate (1120-S, 1065) | SlowBooks Pro 2.33.2, IRS form Rev. December 2025 |

The output is the real IRS form, still editable: check it, fix anything by hand, sign it.

> **No warranty, no support, not tax advice.** This is one user's project. It is not part of
> SlowBooks Pro, and not written, tested or supported by its maintainers. The scripts copy
> numbers onto a form; whether those are the right numbers for your return is for you and your
> preparer to decide. Check every box.

**Your figures stay with you.** The scripts read files you save from SlowBooks and write files
on your own computer. They never contact SlowBooks, the IRS or anyone else, and need no
password or API token.

## Setup

Python 3.10 or later, then once, in this folder:

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Download the blank forms from irs.gov for the year you're filing and put them in `forms/`:
[f941.pdf](https://www.irs.gov/pub/irs-pdf/f941.pdf),
[f8825.pdf](https://www.irs.gov/pub/irs-pdf/f8825.pdf). (Or point to one anywhere with `--form`.)

Then follow the form's own README. Each has an `examples/` folder with made-up figures to try.

## Options on every form

| Option | What |
|---|---|
| `--labels out.pdf` | A check copy: every box shows what the script will put there. Run it on each newly downloaded form. |
| `--flatten` | Print the values into the page: looks the same in every viewer, no longer editable. Use it for the copy you print or file. |
| `--font form` | Keep the form's own font. Default is Courier 10, which the 941 instructions ask for "if possible". |

**Mac Preview** redraws form boxes its own way (the 941's EIN digits crowd the left edge of
their squares). Firefox, Chrome, Acrobat and Quick Look show the file as written. Print from
a `--flatten` copy, or from Firefox. Editing in Preview is fine.

`common/render.py <pdf> <prefix>` writes a PNG per page, to look at a fill.

## Layout, and adding a form

```
common/              shared PDF filling
federal/<form>/      one folder per form
states/<state>/      state forms, when there are some
forms/               the blank PDFs you download (not in the repository)
```

Each form's folder has the script, a README and made-up examples, and works on its own. To
adapt one for your state, copy the closest folder and change the box map. Three rules:

1. **From outside SlowBooks only:** its API pages or export files, never its code or database.
2. **Made-up data only** in examples and tests.
3. **Your company's details are settings,** in a file you write, not in the code.

`.gitignore` leaves out every PDF, CSV and JSON except the examples, so your own figures
aren't committed by accident.

## License

[MIT](LICENSE). SlowBooks Pro has its own license.
