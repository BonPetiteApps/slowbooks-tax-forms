"""Fill the IRS Form 940, the yearly federal unemployment (FUTA) return, from SlowBooks
Pro's payroll figures.

  taxform 940 2026 --from http://localhost:3001    read SlowBooks, then fill
  taxform 940 2026                                 fill again from what was saved
  taxform 940 --labels labels.pdf                  what to call each box in inputs.json

Each year has a folder, filings/940-2026. In place of the year you can give a folder of
your own, with the year in its name (~/Taxes/940-2026). It holds:

  inputs.json             yours: deposits, state unemployment, company, signer
  slowbooks.json          what was read from SlowBooks. No names, no one's pay.
  940-2026.pdf            the filled form, still editable
  940-2026-worksheet.txt  where every line came from
  f940-blank.pdf          the blank form it was filled on

--from asks for an API token at a hidden prompt. It is used for reading only and is
never saved. See the README for how to make one.
OPTIONS.md, in the main folder, explains every option.
"""
import argparse
import pathlib
import re
import shutil
import sys
from datetime import datetime
from decimal import Decimal

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(1, str(ROOT / "common"))
import fill_940 as f  # noqa: E402
import formfill  # noqa: E402
import slowbooks  # noqa: E402
from filing import (FILINGS, blank_form, fingerprint, load, script_version, set_aside, short,  # noqa: E402
                    write_json)

YEAR = re.compile(r"(?<!\d)(20\d\d)(?!\d)")
SIZE = 12  # the 940's instructions ask for 12-point Courier


def folder_for(given: str) -> tuple[pathlib.Path, int]:
    folder = FILINGS / f"940-{given}" if YEAR.fullmatch(given) else pathlib.Path(given).expanduser()
    m = YEAR.search(folder.name)
    if not m:
        sys.exit(f"{given}: give a year like 2026, or a folder with the year in its name")
    return folder, int(m[1])


def split(w2s: list[dict]) -> dict:
    """SlowBooks' 940 has the wages over $7,000 and the exempt ones as one figure. Each
    W-2's Medicare wages tell them apart. Only the totals are kept."""
    wages = [Decimal(str(w["box5_medicare_wages"])) for w in w2s]
    return {"taxable": sum((min(w, f.BASE) for w in wages), f.D0),
            "over_base": sum((max(w - f.BASE, f.D0) for w in wages), f.D0)}


def read(books, year: int) -> dict:
    form = books.get("/api/tax-forms/940", year=year)
    parts = split(books.get("/api/tax-forms/w2", year=year)["w2"])
    quarters = [next(x["amount"] for x in books.get("/api/tax-forms/liability", year=year, quarter=q)["liabilities"]
                     if x["form"] == "940") for q in (1, 2, 3, 4)]
    version = books.get("/health").get("version")
    return {"read": datetime.now().astimezone().isoformat(timespec="seconds"),
            "from": books.base, "company_file": books.served, "slowbooks_version": version,
            "requests": books.asked, "form": form, "split": parts, "quarters": quarters}


def start_inputs(folder: pathlib.Path, year: int) -> str:
    """A new folder's inputs.json: last year's 940, without what was that year's alone.
    With none, the company and signer from the newest 941 beside it."""
    def newest(form):
        found = [(YEAR.search(p.parent.name)[1], p.parent.name, p) for p in folder.parent.glob(f"{form}-*/inputs.json")
                 if YEAR.search(p.parent.name)]
        return max((x for x in found if int(x[0]) < year or (form == "941" and int(x[0]) == year)), default=None)
    inp, said = dict(f.STARTER), "blank"
    if last := newest("940"):
        inp.update({k: v for k, v in load(last[2]).items() if k not in f.THIS_YEAR})
        if isinstance(inp["state_unemployment"], dict):
            inp["state_unemployment"] = {**inp["state_unemployment"], "paid_on_time": "", "paid_late": "", "rates": []}
        said = f"copied from {last[1]}, except that year's amounts, choices and designee"
    elif last := newest("941"):
        old = load(last[2])
        for k in ("company", "signer"):
            if isinstance(old.get(k), dict):
                inp[k] = {**f.STARTER[k], **old[k]}
        inp["trade_name"] = old.get("trade_name") or ""
        said = f"company and signer copied from {last[1]}"
    write_json(folder / "inputs.json", inp)
    return said


def worksheet(data: dict, w: dict, vals: dict, about: list) -> str:
    form, L = data["form"], w["lines"]
    out = [f"Form 940 worksheet, {form['year']}", ""] + [f"{k + ':':<18}{v}" for k, v in about]
    out += ["", f"{'Line':<9}{'On the form':>14}   Where it came from"]
    out.append(f"{'1a':<9}{w['states'][0] if len(w['states']) == 1 else '(blank)':>14}   inputs.json: state_unemployment")
    for k in f.AMOUNT_FIELDS:
        shown = f"{L[k]:,.2f}" if L.get(k) else "(blank)"
        none = {"9": "only if state unemployment tax covers none of the wages", "11": "only for a credit reduction state",
                "10": "only if it covers some of the wages, or was paid late"}
        out.append(f"{k:<9}{shown:>14}   {w['src'].get(k) or none.get(k, 'only if line 12 is over $500')}")
    out.append(f"{'ticked':<9}{', '.join(k for k in f.CHECKS if k in w['ticks'])}")
    if w["steps"]:
        out += ["", "The worksheet for line 10 (in the IRS instructions). Keep it; it isn't filed"]
        out += [f"{k:<9}{v:>14,.2f}" for k, v in w["steps"]]
    out += ["", "From inputs.json", f"{'company.ein':<18}"
            + ("-".join(vals[f.TEXT[k][0]] for k in ("ein2", "ein7") if f.TEXT[k][0] in vals) or "(blank)")]
    names = {**f.TEXT_LABELS, "address": "company.address", "state": "company.state", "zip": "company.zip",
             "designee_pin": "designee.pin"}
    out += [f"{label:<18}{vals.get(f.TEXT[k][0], '(blank)')}" for k, label in names.items()
            if k != "ein7" and not k.startswith("v_")]
    out += ["", f"SlowBooks: {form['num_employees']} employees, {form['num_stubs']} paychecks. FUTA tax by quarter: "
            + ", ".join(f"{Decimal(str(q)):,.2f}" for q in data["quarters"])]
    out += ["", "Checks"] + ([f"- {x}" for x in w["warn"]] or ["- none"])
    return "\n".join(out) + "\n"


def fill(folder: pathlib.Path, year: int, a) -> None:
    saved, inputs = folder / "slowbooks.json", folder / "inputs.json"
    if not saved.exists():
        sys.exit(f"nothing read from SlowBooks in {short(folder)} yet: add --from and SlowBooks' URL")
    data, form = load(saved), blank_form(folder, "f940", a.form)
    formfill.need_form(str(form))
    if int(data["form"]["year"]) != year:
        sys.exit(f"{saved} is for {data['form']['year']}, not {year}")
    try:
        vals, w = f.build_values(data, load(inputs) if inputs.exists() else {})
    except f.InputError as e:
        sys.exit(f"{inputs}: {e}")
    on = formfill.form_year(str(form), r"940 for (\d{4})")
    if on != year:
        w["warn"].insert(0, f"this is the {on or 'unknown'} form but the figures are for {year}: get that year's from "
                            "irs.gov (older ones are under irs.gov/prior-year-forms-and-instructions)")
    if on != f.YEAR:
        w["warn"].insert(0, f"this script was made for the {f.YEAR} form: check every box against the worksheet")

    name = f"940-{year}"
    out = folder / f"{name}{'-flat' if a.flatten else ''}.pdf"
    filled = formfill.fill(str(form), vals, a.font, a.flatten, shrink=True, size=SIZE)
    if not a.flatten and set_aside(out):  # it may have been edited by hand
        set_aside(folder / f"{name}-worksheet.txt")
        print(f"the last one is now {name}-previous.pdf")
    formfill.save(filled, str(out))
    about = [("Filled", datetime.now().astimezone().isoformat(timespec="seconds")),
             ("Figures read", f"{data.get('read', 'unknown')} from {data.get('from', 'unknown')}"),
             ("SlowBooks", " ".join(filter(None, (data.get("slowbooks_version"), data.get("company_file"))))),
             ("Blank form", f"{on or 'unknown year'}, {fingerprint(form)}"), ("Script", script_version())]
    (folder / f"{name}-worksheet.txt").write_text(worksheet(data, w, vals, about), encoding="utf-8")
    kept = folder / "f940-blank.pdf"
    if on == year and form.resolve() != kept.resolve():
        shutil.copyfile(form, kept)
    for x in w["warn"]:
        print("check:", x)
    print(f.summary(w["lines"]))
    print("wrote", short(out))
    print("wrote", short(folder / f"{name}-worksheet.txt"))


def main():
    ap = argparse.ArgumentParser(prog="taxform 940", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("year", nargs="?", help="2026, or a folder with the year in its name")
    slowbooks.source_options(ap)
    ap.add_argument("--labels", metavar="OUT", help="a copy of the form showing what to call each box in inputs.json")
    ap.add_argument("--form", help="the blank form (default: this folder's, else forms/f940.pdf)")
    ap.add_argument("--font", choices=("courier", "form"), default="courier",
                    help="courier (IRS preference, default) or the form's own")
    ap.add_argument("--flatten", action="store_true",
                    help="write a -flat copy with the values printed into the page: looks the same "
                         "everywhere, no longer editable")
    a = ap.parse_args()
    if bool(a.year) == bool(a.labels):
        ap.error("give a year, or --labels")
    if a.labels:
        form = a.form or str(ROOT / "forms" / "f940.pdf")
        formfill.need_form(form)
        formfill.save(formfill.fill(form, f.labels(), a.font, shrink=True, size=SIZE), a.labels)
        print("wrote", a.labels)
        return

    folder, year = folder_for(a.year)
    if a.address:
        formfill.need_form(str(blank_form(folder, "f940", a.form)))  # before asking for a token
        books = slowbooks.SlowBooks(slowbooks.base_address(a.address), slowbooks.ask_token(), a.company)
        data = read(books, year)
        folder.mkdir(parents=True, exist_ok=True)
        set_aside(folder / "slowbooks.json")
        write_json(folder / "slowbooks.json", data)
        print(f"read {year} from SlowBooks{' (' + books.served + ')' if books.served else ''}. "
              "You can revoke the token now")
        if not (folder / "inputs.json").exists():
            print(f"made {short(folder / 'inputs.json')} ({start_inputs(folder, year)}): "
                  "fill it in, then run this again without --from")
    elif a.company:
        ap.error("--company goes with --from")
    fill(folder, year, a)


if __name__ == "__main__":
    main()
