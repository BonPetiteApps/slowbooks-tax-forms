# taxform's options

```
./taxform <form> <period> [options]
```

- **form:** `941`, `940`, `w2`, `1099` or `8825`.
- **period:** the year (`2026`), or the quarter for the 941 (`2027-Q1`). It names the folder under
  `filings/`: `1099 2026` works in `filings/1099-2026`. To keep it somewhere else, give a folder with
  the period in its name: `~/Taxes/1099-2026`.

`./taxform 1099 --help` shows the same options, in short.

## The usual order

| Run | What it does |
|---|---|
| `./taxform 1099 2026 --from URL` | Reads SlowBooks, saves the figures, and makes a first try. Needs a token. |
| *Edit `inputs.json`* | You add what SlowBooks doesn't have. |
| `./taxform 1099 2026` | Makes everything again from the saved figures. Doesn't contact SlowBooks; run it as often as you like. |

Use `--from` again only when the books have changed. It replaces `slowbooks.json` and keeps your
`inputs.json`.

## Every form

| Option | What |
|---|---|
| `--from URL` | Which SlowBooks to read. See below. |
| `--company NAME.db` | Which company in that SlowBooks. **Most people don't need it.** See below. |
| `--font courier` or `form` | The filled text: Courier (the default, which the IRS prefers), or the form's own font. |
| `--help` | The form's options, in short. |

### `--from`: which SlowBooks

It's the start of what your browser shows when you're in SlowBooks, **up to and including the port**.
Anything after that is ignored:

| Browser shows | Use |
|---|---|
| `http://localhost:3001/#/vendors` | `--from http://localhost:3001` |
| `https://books.example.com/#/reports` | `--from https://books.example.com` |

- **The port is part of it.** Two copies of SlowBooks on one computer, one real and one for testing,
  differ only by port, so `:3001` and `:3002` are different books. Leave the port out only if your
  browser shows none.
- **Plain `http` works only for this computer.** Anywhere else it has to be `https`, or your token
  and figures would cross the network unencrypted.
- **Make the token in that same SlowBooks.** One from another copy is refused.

The worksheet says which URL the figures came from. Check it, if you have more than one.

### `--company`: which company in it

One SlowBooks can hold several companies, and you pick one when you sign in. If yours does, the URL
is the same for all of them, so this says which one to read.

Use the company's **file name**, for example `--company maple_street.db`, not the name you see on its
pages. To find it, open that company and go to **Settings → Users and security → API Tokens**. It's in
the sentence **above the table**, after `X-SlowBooks-Company:`. (It isn't a file on your computer.)
Make the token there too: a token works only in the company it was made in.

If your SlowBooks has one company, leave it out.

## Some forms

| Option | Forms | What |
|---|---|---|
| `--form FILE` | 941, 940, w2, 8825 | The blank PDF to fill. Without it: the one this folder used before, or the one in `forms/`. |
| `--labels OUT.pdf` | 941, 940, 8825 | Writes a copy of the blank form with what to call each box, for `inputs.json`. |
| `--flatten` | 941, 940, 8825 | Also writes a `-flat` copy with the values printed into the page. It looks the same in every viewer and can't be edited: use it to print or file. |

## One form

| Option | Form | What |
|---|---|---|
| `--fields OUT.pdf` | 941 | For updating the script: a copy with the PDF's own box names. |
| `--wage-file` | w2 | Writes the file SSA takes. Asks for each full SSN, and puts them in the file. |
| `--iris` | 1099 | Fills the IRS's upload templates. They have full tax IDs. |
| `--preprinted` | 1099 | Copy A and Form 1096 as text only, to print on the IRS's red forms. |
| `--nudge RIGHT,DOWN` | 1099 | With `--preprinted`: moves the text, in inches. For left or up: `--nudge=-0.05,-0.03`. |
| `--forms FOLDER` | 1099 | Where the blank forms and IRS templates are. Without it: `forms/`. |
| `--basis cash` or `accrual` | 8825 | With `--from`: the basis your return uses. Without it: the one SlowBooks' reports use. |
