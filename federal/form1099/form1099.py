"""1099-NEC and 1099-MISC from SlowBooks Pro: the file the IRS takes, and each vendor's copy.

  taxform 1099 2026 --from http://localhost:3001    read SlowBooks, then make the copies
  taxform 1099 2026                                 make them again from what was saved
  taxform 1099 2026 --iris                          also fill in the IRS's upload template
  taxform 1099 2026 --preprinted                    also the text for the IRS's red paper forms

Each year has a folder, filings/1099-2026. In place of the year you can give a folder of
your own, with the year in its name (~/Taxes/1099-2026). It holds:

  inputs.json              yours: company, MISC boxes, what SlowBooks doesn't have
  slowbooks.json           what was read: vendors with their tax IDs, and what they were paid
  1099-2026-worksheet.txt  who gets one, who doesn't, what's missing and what to look at
  copies/                  a PDF for each vendor, on the IRS's form
  iris-nec-2026.csv        with --iris: upload to the IRS's IRIS portal (and iris-misc-2026.csv)
  preprinted/              with --preprinted: Copy A and Form 1096, text only

--from asks for an API token at a hidden prompt. A read-only one is enough. It is never
saved. See the README for how to make one.
"""
import argparse
import os
import pathlib
import re
import sys
from datetime import date, datetime, timedelta

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[1:1] = [str(ROOT / "common")]
import copies_1099 as paper  # noqa: E402
import figures_1099 as fig  # noqa: E402
import iris  # noqa: E402
import slowbooks  # noqa: E402
from filing import FILINGS, fingerprint, load, script_version, set_aside, short, write_json  # noqa: E402

FORMS = ROOT / "forms"
YEAR = re.compile(r"(?<!\d)(20\d\d)(?!\d)")
KEPT = ("id", "name", "company", "address1", "address2", "city", "state", "zip", "country", "tax_id")
E_FILE = 10  # this many information returns, W-2s included, and they can't go on paper


def folder_for(given: str) -> tuple[pathlib.Path, int]:
    folder = FILINGS / f"1099-{given}" if YEAR.fullmatch(given) else pathlib.Path(given).expanduser()
    m = YEAR.search(folder.name)
    if not m:
        sys.exit(f"{given}: give a year like 2026, or a folder with the year in its name")
    return folder, int(m[1])


def read(books, year: int) -> dict:
    """Each 1099 vendor with what SlowBooks counts and everything paid; for the others,
    only the name and the total, and only when it's enough to ask about."""
    summary = {x["vendor_id"]: x for x in books.get("/api/reports/1099-summary", year=year)["items"]}
    least, out = fig.BOXES["NEC"]["1a"][1], []
    for v in books.get("/api/vendors"):
        history = books.get(f"/api/vendors/{v['id']}/payment-history", start_date=f"{year}-01-01",
                            end_date=f"{year}-12-31")
        paid = fig.Decimal(history["total"])
        s = summary.get(v["id"])
        if s and (paid > 0 or s["total_paid"] > 0):
            out.append({**{k: v.get(k) for k in KEPT}, "is_1099": True, "type": s["vendor_1099_type"],
                        "w9": s["w9_on_file"], "counts": fig.Decimal(str(s["total_paid"])), "paid": paid,
                        "paid_from": by_account(history["rows"])})
        elif not s and paid >= least:
            out.append({"id": v["id"], "name": v["name"], "is_1099": False, "paid": paid})
    version = books.get("/health").get("version")
    asked = [a for a in books.asked if "payment-history" not in a]
    return {"read": datetime.now().astimezone().isoformat(timespec="seconds"), "from": books.base,
            "company_file": books.served, "slowbooks_version": version,
            "requests": [*asked, f"/api/vendors/(each)/payment-history for {year}"], "year": year, "vendors": out}


def by_account(rows: list[dict]) -> dict:
    """What a vendor was paid from each account. Money entered on Enter Expenses is
    apart: SlowBooks doesn't count it toward a 1099."""
    out: dict[str, fig.Decimal] = {}
    for r in rows:
        if not r["is_voided"]:
            name = (r["paid_from"] or "unknown account") + (fig.EXPENSES if r["kind"] == "expense" else "")
            out[name] = out.get(name, fig.D0) + fig.Decimal(r["amount"])
    return out


def start_inputs(folder: pathlib.Path, year: int, data: dict) -> str:
    """A new folder's inputs.json: last year's settings, or the company from the W-2s,
    and room for each MISC vendor's box."""
    def before(kind, top):
        found = [(int(m[1]), p) for p in folder.parent.glob(f"{kind}-*/inputs.json")
                 if (m := YEAR.search(p.parent.name)) and int(m[1]) <= top and p.parent != folder]
        return max(found)[1] if found else None

    inp, said = {**fig.STARTER}, "blank"
    if last := before("1099", year - 1):
        old = load(last)
        inp.update({k: old[k] for k in fig.STARTER if k in old})
        inp["vendors"] = {k: {a: b for a, b in v.items() if a not in ("amounts", "state_tax")}
                          for k, v in (old.get("vendors") or {}).items() if "amounts" not in v}
        said = f"copied from {last.parent.name}, except amounts"
    elif w2 := before("w2", year):
        old = load(w2)
        inp.update({k: old[k] for k in ("company", "contact") if k in old})
        said = f"company copied from {w2.parent.name}"
    for v in data["vendors"]:
        if v["is_1099"] and (v["type"] or "NEC").upper() == "MISC":
            inp["vendors"][str(v["id"])] = {"who": v["name"], "box": "", **inp["vendors"].get(str(v["id"]), {})}
    write_json(folder / "inputs.json", inp)
    return said


def private(path: pathlib.Path, data: bytes) -> None:
    """Write a file only you can open."""
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(data)
    path.chmod(0o600)


def due(year: int, month: int, day: int) -> str:
    """The due date, or the next business day. Knows weekends and Presidents' Day."""
    d = date(year, month, day)
    while d.weekday() > 4 or (d.month == 2 and d.weekday() == 0 and 15 <= d.day <= 21):
        d += timedelta(days=1)
    return f"{d:%B} {d.day}, {d.year}"


def blank(kind: str, given: pathlib.Path) -> pathlib.Path | None:
    """The IRS form to fill, once it's there and the right revision."""
    form = given / paper.FILES[kind]
    if not form.is_file():
        print(f"check: no blank form at {short(form)}, so no {kind} PDFs. Download it from "
              f"https://www.irs.gov/pub/irs-pdf/{form.name}")
    elif not paper.right_revision(form, kind):
        print(f"check: {short(form)} isn't the {paper.REVISION} 1099-{kind}, so no {kind} PDFs. Get "
              f"https://www.irs.gov/pub/irs-pdf/{form.name}")
    else:
        return form
    return None


def copy_name(f: dict) -> str:
    name = re.sub(r"[^a-z0-9]+", "-", fig.clean(f["vendor"]["who"], "").lower()).strip("-")
    return f"{name}-{f['vendor']['id']}"


def make_copies(folder: pathlib.Path, year: int, payer: dict, forms: list[dict], a) -> list[str]:
    out, on = folder / "copies", []
    out.mkdir(mode=0o700, exist_ok=True)
    made = set()
    for kind in fig.BOXES:
        mine = [f for f in forms if f["form"] == kind]
        form = blank(kind, a.forms) if mine else None
        if not form:
            continue
        for f in mine:
            path = out / f"1099-{kind.lower()}-{year}-{copy_name(f)}.pdf"
            paper.recipient(form, year, payer, f, path, a.font)
            path.chmod(0o600)
            made.add(path)
        on.append(f"{kind} {fingerprint(form)}")
        if a.preprinted:
            red = folder / "preprinted"
            red.mkdir(mode=0o700, exist_ok=True)
            path = red / f"copy-a-{kind.lower()}-{year}.pdf"
            paper.preprinted(form, year, payer, mine, path, a.nudge)
            path.chmod(0o600)
            print(f"wrote {short(path)}: text only, for the IRS's red 1099-{kind}, two to a page")
            if (f1096 := a.forms / "f1096.pdf").is_file():
                path = red / f"1096-for-{kind.lower()}-{year}.pdf"
                paper.transmittal(f1096, payer, mine, kind, path, a.nudge)
                path.chmod(0o600)
                print(f"wrote {short(path)}: text only, for the IRS's red 1096")
            else:
                print(f"check: no {short(f1096)}, so no Form 1096. Download https://www.irs.gov/pub/irs-pdf/f1096.pdf")
    for old in out.glob(f"1099-*-{year}-*.pdf"):  # a vendor who no longer gets one
        if old not in made and on:
            old.unlink()
    print(f"wrote {len(made)} recipient cop{'y' if len(made) == 1 else 'ies'} in {short(out)}")
    return on


def make_iris(folder: pathlib.Path, year: int, payer: dict, forms: list[dict], where: pathlib.Path) -> None:
    ready = []
    for kind in fig.BOXES:
        if not any(f["form"] == kind for f in forms):
            continue
        template = where / f"iris-{kind.lower()}-{year}.csv"
        if not template.is_file():
            sys.exit(f"no IRS template at {short(template)}. Sign in to IRIS, choose Upload CSV with Form Data, download "
                     f"the {year} 1099-{kind} template, and save it there without opening it in a spreadsheet")
        raw = template.read_bytes()
        ready.append((kind, iris.fill(raw, year, payer, forms, kind), iris.unfilled(raw, kind)))
    for kind, files, unknown in ready:
        for h in unknown:
            print(f"check: the {kind} template's column {h!r} is new to this script: left blank")
        for old in folder.glob(f"iris-{kind.lower()}-{year}*.csv"):
            old.unlink()
        for i, data in enumerate(files):
            path = folder / f"iris-{kind.lower()}-{year}{f'-{i + 1}' if len(files) > 1 else ''}.csv"
            private(path, data)
            print(f"wrote {short(path)}")
    print("They have full tax IDs. Next: upload each at IRIS, and check every form there before you submit")


def worksheet(year: int, payer: dict, forms: list, about: list, problems: list, notes: list, left: list, w2s) -> str:
    out = [f"1099s for {year}: {payer['name'] or '(company name missing)'}", ""]
    out += [f"  {k + ':':<14}{v}" for k, v in about]
    out += ["", "STILL NEEDED before the IRS file can be written"] + ([f"  - {p}" for p in problems] or ["  Nothing."])
    out += ["", "TO LOOK AT"] + ([f"  - {n}" for n in notes] or ["  Nothing."])
    for kind in fig.BOXES:
        mine = [f for f in forms if f["form"] == kind]
        if not mine:
            continue
        out += ["", f"1099-{kind}: {len(mine)}"]
        for f in mine:
            v = f["vendor"]
            out.append(f"  {v['who']}  (SlowBooks vendor {v['id']}, {v['tin_type'] or 'tax ID'} ending "
                       f"{fig.tax_ids.digits(v['tax_id'])[-4:] or 'unknown'})")
            if fig.shown_name(v) != v["who"]:
                out.append(f"      as {fig.shown_name(v)}")
            out += [f"      box {b:<4}{x:>14,.2f}  {fig.BOXES[kind][b][0]}" for b, x in f["box"].items()]
            if st := f["state"]:
                out.append(f"      {st['state']}: withheld {st['withheld']:,.2f}, income {st['income']:,.2f}")
        used = [b for b in fig.BOXES[kind] if fig.total(forms, kind, b)]
        out += ["  Total"] + [f"      box {b:<4}{fig.total(forms, kind, b):>14,.2f}" for b in used]
    out += ["", "PAID, BUT NO 1099"] + ([f"  - {x}" for x in left] or ["  None."])
    kinds, n = {f["form"] for f in forms}, len(forms) + (w2s or 0)
    out += ["", "WHEN AND HOW"]
    if "NEC" in kinds:
        out.append(f"  1099-NEC   to vendors and to the IRS by {due(year + 1, 1, 31)}")
    if "MISC" in kinds:
        later = [f["vendor"]["who"] for f in forms if f["form"] == "MISC" and set(fig.LATER) & set(f["box"])]
        out.append(f"  1099-MISC  to vendors by {due(year + 1, 1, 31)}"
                   + (f" ({', '.join(later)}: {due(year + 1, 2, 15)})" if later else ""))
        out.append(f"             to the IRS by {due(year + 1, 3, 31)} online, {due(year + 1, 2, 28)} on paper")
    counted = f"{len(forms)} 1099s and {w2s} W-2s" if w2s is not None else f"{len(forms)} 1099s, plus your W-2s"
    out.append(f"  {counted}. At {E_FILE} or more in all, the IRS doesn't accept paper"
               + (": file these online." if n >= E_FILE else "."))
    return "\n".join(out) + "\n"


def inches(text: str) -> tuple[float, float]:
    try:
        right, down = (float(x) * 72 for x in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError("two numbers in inches, right then down: 0.05,-0.02") from None
    return right, down


def main():
    ap = argparse.ArgumentParser(prog="taxform 1099", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("year", help="2026, or a folder with the year in its name")
    ap.add_argument("--from", dest="address", metavar="ADDRESS", help="read the figures from SlowBooks here")
    ap.add_argument("--company", metavar="FILE", help="on a server with several companies: the company's file "
                                                      "name, as SlowBooks' Settings show it")
    ap.add_argument("--iris", action="store_true", help="fill in the IRS's upload template (has full tax IDs)")
    ap.add_argument("--preprinted", action="store_true", help="the text of Copy A and Form 1096, for red paper forms")
    ap.add_argument("--nudge", type=inches, default=(0, 0), metavar="RIGHT,DOWN",
                    help="with --preprinted: move the text this many inches, to suit your printer. "
                         "For up or left write --nudge=-0.05,-0.02")
    ap.add_argument("--forms", type=pathlib.Path, default=FORMS, metavar="FOLDER",
                    help="where the blank forms and IRS templates are (default: forms/)")
    ap.add_argument("--font", choices=("courier", "form"), default="courier",
                    help="on the copies: black Courier (default) or the form's own, small and blue")
    a = ap.parse_args()
    folder, year = folder_for(a.year)
    if a.address:
        books = slowbooks.SlowBooks(slowbooks.base_address(a.address), slowbooks.ask_token(), a.company)
        data = read(books, year)
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)
        set_aside(folder / "slowbooks.json")
        write_json(folder / "slowbooks.json", data)
        (folder / "slowbooks.json").chmod(0o600)
        print(f"read {sum(v['is_1099'] for v in data['vendors'])} 1099 vendors for {year}. You can revoke the token now")
        if not (folder / "inputs.json").exists():
            print(f"made {short(folder / 'inputs.json')} ({start_inputs(folder, year, data)}): "
                  "fill it in, then run this again without --from")
    elif a.company:
        ap.error("--company goes with --from")
    saved, inputs = folder / "slowbooks.json", folder / "inputs.json"
    if not saved.exists() and not inputs.exists():
        sys.exit(f"nothing read from SlowBooks in {short(folder)} yet: add --from and SlowBooks' address")

    data = load(saved) if saved.exists() else {"year": year, "vendors": [], "from": "inputs.json only"}
    if int(data["year"]) != year:
        sys.exit(f"{saved} is for {data['year']}, not {year}")
    try:
        payer, forms, problems, notes, left = fig.figures(data, load(inputs) if inputs.exists() else {})
    except fig.InputError as e:
        sys.exit(f"{inputs}: {e}")
    w2 = folder.parent / f"w2-{year}" / "slowbooks.json"
    w2s = len(load(w2).get("w2") or []) if w2.exists() else None
    if a.preprinted and len(forms) + (w2s or 0) >= E_FILE:
        notes.append(f"{len(forms) + (w2s or 0)} information returns: the IRS doesn't accept {E_FILE} or more on paper. "
                     "Use --iris")
    on = make_copies(folder, year, payer, forms, a)
    about = [("Made", datetime.now().astimezone().isoformat(timespec="seconds")),
             ("Figures read", f"{data.get('read', 'not read')} from {data.get('from', 'unknown')}"),
             ("SlowBooks", " ".join(filter(None, (data.get("slowbooks_version"), data.get("company_file"))))),
             ("Copies on", "; ".join(on) or "none"), ("Script", script_version())]
    sheet = folder / f"1099-{year}-worksheet.txt"
    private(sheet, worksheet(year, payer, forms, about, problems, notes, left, w2s).encode())
    for n in notes:
        print("check:", n)
    for p in problems:
        print("needed:", p)
    print("wrote", short(sheet))
    if a.iris:
        if problems:
            sys.exit("the IRS file wasn't written: see what's needed above")
        if not forms:
            sys.exit("nobody needs a 1099, so there's no IRS file")
        make_iris(folder, year, payer, forms, a.forms)


if __name__ == "__main__":
    main()
