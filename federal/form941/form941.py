"""Fill the IRS Form 941 PDF from a folder of pages saved from SlowBooks.

  form941.py --urls <SlowBooks address> <year> <quarter>
  form941.py <folder> [--flatten] [--font form] [--form f941.pdf]
  form941.py --labels <out.pdf>
  form941.py --fields <out.pdf>

--urls     prints the three addresses to open in a browser where you are signed in
           to SlowBooks as an administrator. Save each page as a .json file.
<folder>   holds those files and your inputs file (see examples/), under any
           names. Writes 941-<year>-Q<quarter>.pdf into the same folder.
--labels   a copy of the form showing what to call each box in the inputs file:
           "9 $$" is line 9, "++" is worked out for you, blank isn't filled.
--fields   for updating this script: every box shows its key in fill_941.py, or
           the IRS's own field name in brackets. The IRS revises the 941 often.

It reads and writes files only. It never contacts SlowBooks, needs no password or
token, and can't change your books. The saved payroll file lists everyone's pay:
delete it when you're done.
"""
import argparse
import json
import pathlib
import sys
from decimal import Decimal

from pypdf import PdfReader

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common"))
import fill_941  # noqa: E402
import formfill  # noqa: E402
import gather_941  # noqa: E402

NAMES = {"form": "941 figures", "payroll": "payroll", "settings": "settings", "inputs": "inputs"}


def kind(data) -> str | None:
    """Which file this is, by what's in it."""
    if isinstance(data, dict) and "month_liability" in data:
        return None  # an earlier version's in-between file
    known = gather_941.kind(data)
    if known is None and isinstance(data, dict) and (fill_941.INPUT_KEYS | set(fill_941.RENAMED)) & set(data):
        return "inputs"
    return known


def read_folder(folder: pathlib.Path) -> tuple[dict, list[str]]:
    found, names, notes = {}, {}, []
    for path in sorted(folder.glob("*.json")):
        if path.name.startswith("."):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
        except (OSError, ValueError) as e:
            sys.exit(f"{path}: can't read it as JSON ({e})")
        k = kind(data)
        if k is None:
            notes.append(f"{path.name} isn't one of the SlowBooks pages or an inputs file: skipped")
        elif k in found:
            sys.exit(f"{folder} has two {NAMES[k]} files, {names[k]} and {path.name}: keep one")
        else:
            found[k], names[k] = data, path.name
    if "form" not in found:
        for n in notes:
            print("check:", n)
        sys.exit(f"no 941 figures in {folder}: save the /api/tax-forms/941 page there as a .json file "
                 "(--urls prints its address)")
    if "inputs" not in found:
        notes.append("no inputs file: deposits, signer and the rest are left out (see README.md)")
    return found, notes


def run(folder: pathlib.Path, form_path: str, font: str, flatten: bool) -> None:
    found, warn = read_folder(folder)
    data, notes = gather_941.gather(found["form"], found.get("payroll"), found.get("settings"))
    try:
        vals, more = fill_941.build_values(data, found.get("inputs", {}))
    except fill_941.InputError as e:
        sys.exit(str(e))
    warn += notes + more
    year, quarter = int(data["form"]["year"]), int(data["form"]["quarter"])
    form_year = formfill.form_year(form_path, r"941 for (\d{4})")
    if form_year and form_year != year:
        warn.insert(0, f"this is the {form_year} form but the figures are for {year}: "
                       "download that year's 941 from irs.gov")
    out = folder / f"941-{year}-Q{quarter}{'-flat' if flatten else ''}.pdf"
    filled = formfill.fill(form_path, vals, font, flatten)
    if out.exists() and not flatten:  # it may have been edited by hand
        kept = out.with_name(f"{out.stem}-previous.pdf")
        out.replace(kept)
        print("the last one is now", kept)
    formfill.save(filled, str(out))
    for w in warn:
        print("check:", w)
    print(fill_941.summary(vals))
    print("wrote", out)


def main():
    if sys.argv[1:2] == ["--urls"]:
        ap = argparse.ArgumentParser(prog="form941.py --urls")
        ap.add_argument("base")
        ap.add_argument("year", type=int)
        ap.add_argument("quarter", type=int, choices=(1, 2, 3, 4))
        a = ap.parse_args(sys.argv[2:])
        print("\n".join(gather_941.urls(a.base, a.year, a.quarter)))
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?", type=pathlib.Path)
    ap.add_argument("--labels", metavar="OUT")
    ap.add_argument("--fields", metavar="OUT")
    ap.add_argument("--form", default=str(ROOT / "forms" / "f941.pdf"))
    ap.add_argument("--font", choices=("courier", "form"), default="courier",
                    help="courier (IRS preference, default) or the form's own Times")
    ap.add_argument("--flatten", action="store_true",
                    help="write a -flat copy with the values printed into the page: looks the same "
                         "everywhere, no longer editable")
    a = ap.parse_args()
    if sum(map(bool, (a.folder, a.labels, a.fields))) != 1:
        ap.error("give a folder, or --labels, or --fields")
    if a.folder and not a.folder.is_dir():
        ap.error(f"{a.folder} isn't a folder")
    formfill.need_form(a.form)
    if fill_941.FORM_REV not in formfill.form_text(a.form):
        print(f"WARNING: this form isn't the {fill_941.FORM_REV} revision this map was made for; "
              "run --fields and check every box", file=sys.stderr)
    if a.folder:
        run(a.folder, a.form, a.font, a.flatten)
        return
    vals = fill_941.labels() if a.labels else fill_941.field_names(PdfReader(a.form).get_fields())
    formfill.save(formfill.fill(a.form, vals, a.font), a.labels or a.fields)
    print("wrote", a.labels or a.fields)


if __name__ == "__main__":
    main()
