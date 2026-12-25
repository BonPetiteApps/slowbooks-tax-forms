"""Fill the IRS Form 8825 from SlowBooks Pro's P&L by Class.

  taxform 8825 2026 --from http://localhost:3001    read SlowBooks, then fill
  taxform 8825 2026                                 fill again from what was saved
  taxform 8825 --labels labels.pdf                  a copy of the form with every box named

Each year has a folder, filings/8825-2026. In place of the year you can give a folder
of your own, with the year in its name (~/Taxes/8825-2026). It holds:

  inputs.json              yours: which class is which property, which accounts go on
                           which line, addresses, days, depreciation. Started for you.
  slowbooks.json           what was read from SlowBooks: the year's P&L by Class
  8825-2026.pdf            the filled form, still editable
  8825-2026-detail.csv     every amount behind every box, by property, line and account
  8825-2026-worksheet.txt  the totals, what was left out, and the checks
  f8825-blank.pdf          the blank form it was filled on

--from asks for an API token at a hidden prompt. A read-only token is enough. It is
never saved. See the README for how to make one.
OPTIONS.md, in the main folder, explains every option.
"""
import argparse
import csv
import pathlib
import re
import shutil
import sys
from datetime import datetime
from decimal import Decimal

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common"))
import fill_8825 as f  # noqa: E402
import formfill  # noqa: E402
import slowbooks  # noqa: E402
from filing import (FILINGS, blank_form, fingerprint, load, script_version, set_aside, short,  # noqa: E402
                    write_json)

YEAR = re.compile(r"(?<!\d)(20\d\d)(?!\d)")
THIS_YEAR = ("fair_rental_days", "personal_use_days", "depreciation", "lines")  # not carried to the next


def year_of(name: str) -> int | None:
    m = YEAR.search(name)
    return int(m[1]) if m else None


def folder_for(given: str) -> tuple[pathlib.Path, int]:
    folder = FILINGS / f"8825-{given}" if YEAR.fullmatch(given) else pathlib.Path(given).expanduser()
    year = year_of(folder.name)
    if not year:
        sys.exit(f"{given}: give a year like 2026, or a folder with the year in its name")
    return folder, year


def read(books, year: int, basis: str | None) -> dict:
    query = {"start_date": f"{year}-01-01", "end_date": f"{year}-12-31"}
    pl = books.get("/api/reports/profit-loss-by-class", **query, **({"basis": basis} if basis else {}))
    version = books.get("/health").get("version")
    return {"read": datetime.now().astimezone().isoformat(timespec="seconds"),
            "from": books.base, "company_file": books.served, "slowbooks_version": version,
            "requests": books.asked, "start_date": pl["start_date"], "end_date": pl["end_date"],
            "basis": pl.get("basis"), "total_net_income": str(pl["total_net_income"]), "amounts": f.amounts(pl)}


def new_property(classes: list) -> dict:
    return {"classes": classes, "address": "", "type": "", "fair_rental_days": "", "personal_use_days": "",
            "depreciation": ""}


def starter(rows: list) -> dict:
    """A first inputs.json: a property for each class with rents, and common account names."""
    rented = {cls for section, account, cls, _ in rows
              if section in f.INCOME_SECTIONS and f.matches(account, f.LINES_STARTER["2a"])}
    tops = sorted(c for c in rented if not any(c.startswith(other + ":") for other in rented))
    return {"name": "", "ein": "", "include_subclasses": True, "allocate_by_rents": [], "ignore_classes": [],
            "ignore_accounts": [], "lines": f.LINES_STARTER,
            "properties": [new_property([c]) for c in tops] or [new_property([""])],
            "line21": "", "line22a": "", "line22b": []}


def inputs_in(folder: pathlib.Path) -> pathlib.Path:
    """The folder's inputs.json, which was called config.json at first."""
    new, old = folder / "inputs.json", folder / "config.json"
    return old if old.exists() and not new.exists() else new


def rename_config(folder: pathlib.Path) -> None:
    old, new = folder / "config.json", folder / "inputs.json"
    if old.exists() and new.exists():
        print(f"check: {short(old)} isn't used: inputs.json is there too")
    elif old.exists():
        old.rename(new)
        print(f"renamed {short(old)} to inputs.json, as the other forms call it")


def start_inputs(folder: pathlib.Path, year: int, rows: list) -> str:
    """A new folder's inputs.json: the last year's, without that year's own figures."""
    earlier = [(year_of(d.name), inputs_in(d)) for d in folder.parent.glob("8825*")
               if (year_of(d.name) or year) < year and inputs_in(d).exists()]
    if earlier:
        _, last = max(earlier)
        cfg = load(last)
        cfg.pop("year", None)
        cfg.update({"line21": "", "line22a": "", "line22b": []})
        cfg["properties"] = [{**new_property([]), **{k: v for k, v in p.items() if k not in THIS_YEAR}}
                             for p in cfg.get("properties") or []]
        said = f"copied from {last.parent.name}, except days, depreciation and replaced lines"
    else:
        cfg = starter(rows)
        said = "a start: check that each property is one property"
    write_json(folder / "inputs.json", cfg)
    return said


def worksheet(about: list, cfg: dict, results: list, detail: list, left_out: dict, total: Decimal,
              warn: list) -> str:
    out = ["Form 8825 worksheet", ""] + [f"{k + ':':<18}{v}" for k, v in about]
    out += ["", "On the form (whole dollars)", f"{'':<4}{'Rents (2a)':>12}{'Other (2b)':>12}{'Expenses (18)':>15}"
                                               f"{'Net (19)':>12}   Property"]
    for p, W in zip(cfg["properties"], results):
        out.append(f"{p['letter']:<4}{W['2a']:>12,}{W['2b']:>12,}{W['18']:>15,}{W['19']:>12,}   "
                   + (p.get("address") or "; ".join(p["classes"])).replace("\n", ", "))
    a, b, c, d = (sum(W[k] for W in results) for k in ("2a", "2b", "18", "19"))
    out += [f"{'All':<4}{a:>12,}{b:>12,}{c:>15,}{d:>12,}", "",
            "Every amount behind these, by line and account, is in the detail.csv beside this file.", "",
            "From SlowBooks' net income to the form"]
    placed = sum((v if ln in ("2a", "2b") else -v for _, ln, acct, v in detail if not acct.startswith("(inputs")),
                 Decimal(0))
    out += [f"{total:>16,.2f}  SlowBooks' net income, all classes"]
    out += [f"{-v:>16,.2f}  left out: {k}" for k, v in sorted(left_out.items())]
    out += [f"{placed:>16,.2f}  on the form, before depreciation, replaced lines and rounding"]
    out += ["", "Checks"] + ([f"- {w}" for w in warn] or ["- none"])
    return "\n".join(out) + "\n"


def write_forms(folder: pathlib.Path, name: str, form: str, sets: list, a) -> list[pathlib.Path]:
    if a.flatten:  # one file: page 2 again for each further 4 properties
        w = formfill.fill(form, sets[0], a.font, True)
        for extra in sets[1:]:
            w.add_page(formfill.fill(form, extra, a.font, True).pages[1])
        formfill.save(w, str(folder / f"{name}-flat.pdf"))
        return [folder / f"{name}-flat.pdf"]
    filled = [formfill.fill(form, s, a.font) for s in sets]
    before = [folder / f"{name}.pdf", *sorted(p for p in folder.glob(f"{name}-page2-*.pdf")
                                              if not p.stem.endswith("-previous"))]
    if any([set_aside(p) for p in before]):  # they may have been edited by hand
        for rest in ("-worksheet.txt", "-detail.csv"):
            set_aside(folder / f"{name}{rest}")
        print(f"the last one is now {name}-previous.pdf")
    out = []
    for n, w in enumerate(filled, 1):
        if n > 1:
            w.remove_page(0)
        out.append(folder / (f"{name}.pdf" if n == 1 else f"{name}-page2-{n}.pdf"))
        formfill.save(w, str(out[-1]))
    return out


def fill(folder: pathlib.Path, year: int, a) -> None:
    saved, inputs = folder / "slowbooks.json", folder / "inputs.json"
    if not saved.exists():
        sys.exit(f"nothing read from SlowBooks in {short(folder)} yet: add --from and SlowBooks' URL")
    if not inputs.exists():
        sys.exit(f"no inputs.json in {short(folder)}: read SlowBooks again with --from to get a new one")
    data, cfg = load(saved), load(inputs)
    if (data["start_date"], data["end_date"]) != (f"{year}-01-01", f"{year}-12-31"):
        sys.exit(f"{short(saved)} is for {data['start_date']} to {data['end_date']}, not {year}")
    form = blank_form(folder, "f8825", a.form)
    formfill.need_form(str(form))
    formfill.check_revision(str(form), f.FORM_REV)
    right_form = f.FORM_REV in formfill.form_text(str(form))
    m = f.field_map(str(form))

    for i, p in enumerate(cfg.get("properties") or []):
        if isinstance(p, dict):
            p["letter"] = p.get("letter") or (chr(65 + i) if i < 26 else f"A{chr(65 + i - 26)}")
    rows = f.book_rows(data)
    results, detail, warn, left_out = f.compute(rows, cfg)
    if cfg.get("year") and str(cfg["year"]) != str(year):
        warn.insert(0, f"inputs.json says year {cfg['year']} but this is {year}")
    total = Decimal(str(data["total_net_income"]))
    if sum((f.net(s, amt) for s, _, _, amt in rows), Decimal(0)) != total:
        warn.insert(0, "SlowBooks' accounts don't add up to its own net income: don't use this until you know why")

    name = f"8825-{year}"
    out = write_forms(folder, name, str(form), f.values(m, cfg, results), a)
    about = [("Filled", datetime.now().astimezone().isoformat(timespec="seconds")),
             ("Figures read", f"{data.get('read', 'unknown')} from {data.get('from', 'unknown')}"),
             ("Period", f"{data['start_date']} to {data['end_date']}, {data.get('basis') or 'unknown'} basis"),
             ("SlowBooks", " ".join(filter(None, (data.get("slowbooks_version"), data.get("company_file"))))),
             ("Blank form", f"{f.FORM_REV if right_form else 'other revision'}, {fingerprint(form)}"),
             ("Script", script_version())]
    out += [folder / f"{name}-detail.csv", folder / f"{name}-worksheet.txt"]
    with open(out[-2], "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Property", "Address", "Line", "Account", "Amount"])
        addr = {p["letter"]: (p.get("address") or "").replace("\n", ", ") for p in cfg["properties"]}
        order = list(addr)
        for letter, ln, account, v in sorted(detail, key=lambda d: (order.index(d[0]), f.LINES.index(d[1]),
                                                                    d[2].startswith("(inputs"), d[2])):
            w.writerow([letter, addr[letter], ln, account, f"{v:.2f}"])
    out[-1].write_text(worksheet(about, cfg, results, detail, left_out, total, warn), encoding="utf-8")
    kept = folder / "f8825-blank.pdf"
    if right_form and form.resolve() != kept.resolve():
        shutil.copyfile(form, kept)
    for w in warn:
        print("check:", w)
    print(f"{year}, {data.get('basis') or 'unknown'} basis")
    for p, W in zip(cfg["properties"], results):
        print(f"  {p['letter']}  rents {W['2a']:>9,}  expenses {W['18']:>9,}  net {W['19']:>9,}  "
              + (p.get("address") or "; ".join(p["classes"])).replace("\n", ", "))
    for path in out:
        print("wrote", short(path))


def main():
    ap = argparse.ArgumentParser(prog="taxform 8825", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("year", nargs="?", help="2026, or a folder with the year in its name")
    slowbooks.source_options(ap)
    ap.add_argument("--basis", choices=("cash", "accrual"), help="with --from: the basis your return uses "
                                                                 "(default: the one SlowBooks' reports use)")
    ap.add_argument("--labels", metavar="OUT", help="a copy of the form with every box named")
    ap.add_argument("--form", help="the blank form (default: this folder's, else forms/f8825.pdf)")
    ap.add_argument("--font", choices=("courier", "form"), default="courier",
                    help="courier (default) or the form's own font")
    ap.add_argument("--flatten", action="store_true",
                    help="write a -flat copy with the values printed into the page: looks the same "
                         "everywhere, no longer editable")
    a = ap.parse_args()
    if bool(a.year) == bool(a.labels):
        ap.error("give a year, or --labels")
    if (a.company or a.basis) and not a.address:
        ap.error("--company and --basis go with --from")
    if a.labels:
        form = a.form or str(ROOT / "forms" / "f8825.pdf")
        formfill.need_form(form)
        formfill.check_revision(form, f.FORM_REV)
        formfill.save(formfill.fill(form, f.label_values(f.field_map(form)), a.font), a.labels)
        print("wrote", a.labels)
        return

    folder, year = folder_for(a.year)
    rename_config(folder)
    if a.address:
        formfill.need_form(str(blank_form(folder, "f8825", a.form)))  # before asking for a token
        books = slowbooks.SlowBooks(slowbooks.base_address(a.address), slowbooks.ask_token(), a.company)
        data = read(books, year, a.basis)
        if not data["amounts"]:
            sys.exit(f"SlowBooks has no income or expenses in {year}: nothing was saved")
        folder.mkdir(parents=True, exist_ok=True)
        set_aside(folder / "slowbooks.json")
        write_json(folder / "slowbooks.json", data)
        print(f"read {year} from SlowBooks{' (' + books.served + ')' if books.served else ''}. "
              "You can revoke the token now")
        if not (folder / "inputs.json").exists():
            said = start_inputs(folder, year, f.book_rows(data))
            print(f"made {short(folder / 'inputs.json')} ({said}). Fill it in, then run this again without --from")
    fill(folder, year, a)


if __name__ == "__main__":
    main()
