"""Fill the IRS Form 941 from SlowBooks Pro's payroll figures.

  taxform 941 2027-Q1 --from http://localhost:3001    read SlowBooks, then fill
  taxform 941 2027-Q1                                 fill again from what was saved
  taxform 941 --labels labels.pdf                     what to call each box in inputs.json

Each quarter has a folder, filings/941-2027-Q1. In place of the quarter you can give a
folder of your own, with the quarter in its name (~/Taxes/941-2027-Q1). It holds:

  inputs.json               yours: deposits, company, signer. Made for you the first time.
  slowbooks.json            what was read from SlowBooks. No names, no one's pay.
  941-2027-Q1.pdf           the filled form, still editable
  941-2027-Q1-worksheet.txt where every line came from
  f941-blank.pdf            the blank form it was filled on

--from asks for an API token at a hidden prompt. It is used for reading only and is
never saved. See the README for how to make one.
"""
import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
from datetime import datetime
from decimal import Decimal

from pypdf import PdfReader

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common"))
import fill_941  # noqa: E402
import formfill  # noqa: E402
import gather_941  # noqa: E402
import slowbooks  # noqa: E402
import worksheet_941  # noqa: E402

FILINGS = ROOT / "filings"
PERIOD = re.compile(r"(\d{4})-?Q([1-4])(?!\d)", re.I)


def period(name: str) -> tuple[int, int] | None:
    m = PERIOD.search(name)
    return (int(m[1]), int(m[2])) if m else None


def folder_for(given: str) -> tuple[pathlib.Path, int, int]:
    plain = PERIOD.fullmatch(given)
    folder = FILINGS / f"941-{plain[1]}-Q{plain[2]}" if plain else pathlib.Path(given).expanduser()
    when = period(folder.name)
    if not when:
        sys.exit(f"{given}: give a quarter like 2027-Q1, or a folder with the quarter in its name")
    return folder, *when


def load(path: pathlib.Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    except (OSError, ValueError) as e:
        sys.exit(f"{path}: can't read it as JSON ({e})")
    if not isinstance(data, dict):
        sys.exit(f"{path}: it should be one group, {{ ... }}")
    return data


def short(path: pathlib.Path) -> str:
    """The path as you'd type it from where you are."""
    try:
        return str(path.resolve().relative_to(pathlib.Path.cwd()))
    except ValueError:
        return str(path)


def write_json(path: pathlib.Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, default=str, ensure_ascii=False) + "\n", encoding="utf-8")


def set_aside(path: pathlib.Path) -> bool:
    """Keep the one before as ...-previous, one back."""
    if not path.exists():
        return False
    path.replace(path.with_name(f"{path.stem}-previous{path.suffix}"))
    return True


def start_inputs(folder: pathlib.Path, when: tuple[int, int]) -> str:
    """A new folder's inputs.json: the last quarter's, without what belongs to that
    quarter alone, or a blank one."""
    earlier = [(period(p.parent.name), p) for p in folder.parent.glob("*/inputs.json")
               if period(p.parent.name) and period(p.parent.name) < when]
    if earlier:
        _, last = max(earlier)
        inp = {**load(last), **{k: fill_941.STARTER[k] for k in fill_941.THIS_QUARTER}}
        said = f"copied from {last.parent.name}, except deposits, overpayment and lines"
    else:
        inp, said = fill_941.STARTER, "blank"
    write_json(folder / "inputs.json", inp)
    return said


def blank_form(folder: pathlib.Path, given: str | None) -> pathlib.Path:
    """The form to fill: the one given, else the one this folder was filled on
    before, else the downloaded one."""
    kept = folder / "f941-blank.pdf"
    return pathlib.Path(given) if given else kept if kept.exists() else ROOT / "forms" / "f941.pdf"


def script_version() -> str:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "describe", "--always", "--dirty"],
                           capture_output=True, text=True)
        return r.stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def known_revision(form: pathlib.Path) -> bool:
    ok = fill_941.FORM_REV in formfill.form_text(str(form))
    if not ok:
        print(f"WARNING: this form isn't the {fill_941.FORM_REV} revision this script was made for; "
              "run --fields and check every box", file=sys.stderr)
    return ok


def fill(folder: pathlib.Path, year: int, quarter: int, a) -> None:
    saved, inputs = folder / "slowbooks.json", folder / "inputs.json"
    if not saved.exists():
        sys.exit(f"nothing read from SlowBooks in {short(folder)} yet: add --from and SlowBooks' address")
    data = load(saved)
    form = blank_form(folder, a.form)
    formfill.need_form(str(form))
    inp = load(inputs) if inputs.exists() else {}
    if (int(data["form"]["year"]), int(data["form"]["quarter"])) != (year, quarter):
        sys.exit(f"{saved} is for {data['form']['year']} Q{data['form']['quarter']}, not {year} Q{quarter}")
    try:
        vals, warn = fill_941.build_values(data, inp)
    except fill_941.InputError as e:
        sys.exit(f"{inputs}: {e}")
    warn = gather_941.notes(data) + warn
    right_form = known_revision(form)
    form_year = formfill.form_year(str(form), r"941 for (\d{4})")
    if form_year and form_year != year:
        right_form = False
        warn.insert(0, f"this is the {form_year} form but the figures are for {year}: "
                       "download that year's 941 from irs.gov")

    name = f"941-{year}-Q{quarter}"
    out = folder / f"{name}{'-flat' if a.flatten else ''}.pdf"
    filled = formfill.fill(str(form), vals, a.font, a.flatten)
    if not a.flatten and set_aside(out):  # it may have been edited by hand
        set_aside(folder / f"{name}-worksheet.txt")
        print(f"the last one is now {name}-previous.pdf")
    formfill.save(filled, str(out))
    about = [("Filled", datetime.now().astimezone().isoformat(timespec="seconds")),
             ("Figures read", f"{data.get('read', 'unknown')} from {data.get('from', 'unknown')}"),
             ("SlowBooks", " ".join(filter(None, (data.get("slowbooks_version"), data.get("company_file"))))),
             ("Blank form", f"{fill_941.FORM_REV if fill_941.FORM_REV in formfill.form_text(str(form)) else 'other revision'}, "
                            f"sha256 {hashlib.sha256(form.read_bytes()).hexdigest()[:16]}"),
             ("Script", script_version())]
    (folder / f"{name}-worksheet.txt").write_text(worksheet_941.text(data, inp, vals, about, warn), encoding="utf-8")
    kept = folder / "f941-blank.pdf"
    if right_form and form.resolve() != kept.resolve():
        shutil.copyfile(form, kept)
    for w in warn:
        print("check:", w)
    print(fill_941.summary(vals))
    print("wrote", short(out))
    print("wrote", short(folder / f"{name}-worksheet.txt"))


def main():
    ap = argparse.ArgumentParser(prog="taxform 941", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quarter", nargs="?", help="2027-Q1, or a folder with the quarter in its name")
    ap.add_argument("--from", dest="address", metavar="ADDRESS", help="read the figures from SlowBooks here")
    ap.add_argument("--company", metavar="FILE", help="on a server with several companies: the company's file "
                                                      "name, as SlowBooks' Settings show it")
    ap.add_argument("--labels", metavar="OUT", help="a copy of the form showing what to call each box in inputs.json")
    ap.add_argument("--fields", metavar="OUT", help="for updating the script: a copy showing the form's own box names")
    ap.add_argument("--form", help="the blank form (default: this folder's, else forms/f941.pdf)")
    ap.add_argument("--font", choices=("courier", "form"), default="courier",
                    help="courier (IRS preference, default) or the form's own Times")
    ap.add_argument("--flatten", action="store_true",
                    help="write a -flat copy with the values printed into the page: looks the same "
                         "everywhere, no longer editable")
    a = ap.parse_args()
    if sum(map(bool, (a.quarter, a.labels, a.fields))) != 1:
        ap.error("give a quarter, or --labels, or --fields")
    if a.labels or a.fields:
        form = a.form or str(ROOT / "forms" / "f941.pdf")
        formfill.need_form(form)
        known_revision(form)
        vals = fill_941.labels() if a.labels else fill_941.field_names(PdfReader(form).get_fields())
        formfill.save(formfill.fill(form, vals, a.font), a.labels or a.fields)
        print("wrote", a.labels or a.fields)
        return

    folder, year, quarter = folder_for(a.quarter)
    if a.address:
        formfill.need_form(str(blank_form(folder, a.form)))  # before asking for a token
        books = slowbooks.SlowBooks(slowbooks.base_address(a.address), slowbooks.ask_token(), a.company)
        data = gather_941.read(books, year, quarter)
        folder.mkdir(parents=True, exist_ok=True)
        set_aside(folder / "slowbooks.json")
        write_json(folder / "slowbooks.json", data)
        print(f"read {year} Q{quarter} from SlowBooks{' (' + books.served + ')' if books.served else ''}. "
              "You can revoke the token now")
        if not (folder / "inputs.json").exists():
            print(f"made {short(folder / 'inputs.json')} ({start_inputs(folder, (year, quarter))}): "
                  "fill it in, then run this again without --from")
    elif a.company:
        ap.error("--company goes with --from")
    fill(folder, year, quarter, a)


if __name__ == "__main__":
    main()
