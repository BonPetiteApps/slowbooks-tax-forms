"""W-2s from SlowBooks Pro: the wage file SSA takes, and each employee's copies.

  taxform w2 2026 --from http://localhost:3001    read SlowBooks, then make the copies
  taxform w2 2026                                 make them again from what was saved
  taxform w2 2026 --wage-file                     ask for each SSN, then write the file to upload

Each year has a folder, filings/w2-2026. In place of the year you can give a folder of
your own, with the year in its name (~/Taxes/w2-2026). It holds:

  inputs.json              yours: company, contact, state account, what SlowBooks doesn't have
  slowbooks.json           what was read: the W-2s, the W-3 and the four 941s' wage totals
  w2-2026-worksheet.txt    every box for every employee, what's missing and what to look at
  copies/                  a PDF for each employee, on the IRS's form
  w2-2026-efw2.txt         the wage file, with full SSNs: upload it, then keep it somewhere safe
                           (with two states or more, also one for each: w2-2026-efw2-ID.txt)

--from asks for an API token at a hidden prompt. It is used for reading only and is
never saved. See the README for how to make one.
OPTIONS.md, in the main folder, explains every option.
"""
import argparse
import getpass
import importlib
import os
import pathlib
import re
import shutil
import sys
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(1, str(ROOT / "common"))
import copies_w2  # noqa: E402
import efw2  # noqa: E402
import figures_w2 as fig  # noqa: E402
import slowbooks  # noqa: E402
from filing import FILINGS, fingerprint, load, script_version, set_aside, short, write_json  # noqa: E402

PARTS = ("STATE", "NAME", "CODE", "UPLOAD", "REPORT", "TESTED", "NEEDS", "EACH_YEAR",
         "clean", "problems", "employee", "figures", "notes", "total")
YEAR = re.compile(r"(?<!\d)(20\d\d)(?!\d)")
QUARTER = ("quarter", "federal_income_tax_withheld", "social_security_wages", "medicare_wages")
THIS_YEAR = ("closing", "resubmission_wfid", "employer_pin")  # not carried to the next


def find_states(root: pathlib.Path) -> dict:
    """Each states/<state>/w2_<state>.py, by its two letters. Folders starting with _
    (the template) are left out. states/README.md says what a module needs."""
    out = {}
    for path in sorted(root.glob("[!_]*/w2_*.py")):
        sys.path.append(str(path.parent))
        m = importlib.import_module(path.stem)
        if missing := [k for k in PARTS if not hasattr(m, k)]:
            sys.exit(f"{short(path)} has no {', '.join(missing)}: see states/README.md")
        if not re.fullmatch("[A-Z]{2}", m.STATE) or m.STATE == "XX" or not re.fullmatch(r"\d\d", m.CODE) or m.CODE == "00":
            sys.exit(f"{short(path)}: STATE is the state's two letters and CODE its two digits in SSA's list, "
                     f"not {m.STATE} and {m.CODE}")
        if m.STATE in out:
            sys.exit(f"{short(path)}: {m.STATE} is already in {short(pathlib.Path(out[m.STATE].__file__))}")
        out[m.STATE] = m
    return out


STATES = find_states(ROOT / "states")


def folder_for(given: str) -> tuple[pathlib.Path, int]:
    folder = FILINGS / f"w2-{given}" if YEAR.fullmatch(given) else pathlib.Path(given).expanduser()
    m = YEAR.search(folder.name)
    if not m:
        sys.exit(f"{given}: give a year like 2026, or a folder with the year in its name")
    return folder, int(m[1])


def paid_in(books, year: int, w2s: list[dict]) -> dict:
    """The states each one-state employee's paychecks were in. The W-2 doesn't say, and
    their work state may have changed since; the state unemployment figures go by paycheck."""
    ask = {str(w["employee_id"]) for w in w2s if fig.one_state(w)}
    maybe = {str(s or "").strip().upper() for w in w2s for s in (
        (w["employee"] or {}).get("work_state"), (w["employee"] or {}).get("state"), *(x["state"] for x in w.get("states") or []))}
    out: dict[str, list[str]] = {i: [] for i in sorted(ask, key=int)}
    for st in sorted(maybe - {""}) if ask else []:
        there = {str(e["employee_id"]) for q in (1, 2, 3, 4)
                 for e in books.get("/api/tax-forms/sui", year=year, quarter=q, state=st)["employees"]}
        for i in there & ask:
            out[i].append(st)
    return out


def read(books, year: int) -> dict:
    w2 = books.get("/api/tax-forms/w2", year=year)
    states = paid_in(books, year, w2["w2"])
    quarters = [books.get("/api/tax-forms/941", year=year, quarter=q) for q in (1, 2, 3, 4)]
    version = books.get("/health").get("version")
    return {"read": datetime.now().astimezone().isoformat(timespec="seconds"),
            "from": books.base, "company_file": books.served, "slowbooks_version": version,
            "requests": books.asked, **w2, "paid_in": states, "company": quarters[-1].get("company"), "quarters": [{k: q[k] for k in QUARTER} for q in quarters]}


def start_inputs(folder: pathlib.Path, year: int, data: dict) -> str:
    """A new folder's inputs.json: last year's settings, or blanks, and this year's
    employees with room for what SlowBooks doesn't have."""
    earlier = [(int(YEAR.search(p.parent.name)[1]), p) for p in folder.parent.glob("w2*/inputs.json")
               if YEAR.search(p.parent.name) and int(YEAR.search(p.parent.name)[1]) < year]
    old, said = {}, "blank"
    if earlier:
        last = max(earlier)[1]
        old = {k: v for k, v in load(last).items() if k not in THIS_YEAR}
        for st, s in (old.get("states") or {}).items():
            for k in STATES[st.upper()].EACH_YEAR if st.upper() in STATES else ():
                s[k] = ""
        said = f"copied from {last.parent.name}, except the employees' boxes and the states' amounts for the year"
    inp, was = {**fig.STARTER, **old}, old.get("employees") or {}
    if not old:
        used = {(w["employee"] or {}).get("work_state") for w in data["w2"]}
        used |= {st for states in (data.get("paid_in") or {}).values() for st in states}
        used |= {s["state"] for w in data["w2"] for s in w.get("states") or []}
        inp["states"] = {st: dict.fromkeys(m.NEEDS, "") for st, m in STATES.items() if st in used}
        if data.get("company"):  # SlowBooks 2.34.0 on
            inp["company"] = {k: data["company"].get(k) or "" for k in fig.COMPANY["company"]}
            said = "with SlowBooks' company details"
    inp["employees"] = {
        str(w["employee_id"]): {"who": "", "middle": "", "suffix": "", **{k: v for k, v in was.get(str(w["employee_id"]), {}).items() if k != "work_state"},
                                **{"who": (w["employee"] or {}).get("name"), "boxes": {}}} for w in data["w2"]}
    write_json(folder / "inputs.json", inp)
    return said


def private(path: pathlib.Path, data: bytes) -> None:
    """Write a file only you can open."""
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(data)
    path.chmod(0o600)


def ask_ssns(people: list[dict]) -> dict:
    """Each employee's number, at a hidden prompt or a line each from a pipe. Kept in
    memory only, until the wage file is written."""
    out: dict[str, str] = {}
    print("Each employee's Social Security number, as on their card (hidden, not saved except in the wage file).")
    print("Press Return if you don't have one: the file will say so.")
    for e in people:
        hint = f"{e['who']}{', ending ' + e['last4'] if e['last4'] else ''}: "
        while True:
            typed = (getpass.getpass(hint) if sys.stdin.isatty() else sys.stdin.readline()).strip()
            ssn = efw2.digits(typed)
            why = fig.bad_ssn(ssn, e["last4"], out.values()) if typed else None
            if not why:
                break
            if not sys.stdin.isatty():
                sys.exit(f"{e['who']}: {why}")
            print(f"  {why}: try again")
        out[e["id"]] = ssn
        if not typed:
            print(f"check: {e['who']}: no SSN given. The file has zeros, and you'll owe SSA a W-2c with the number")
    return out


def copy_name(e: dict) -> str:
    name = re.sub(r"[^a-z0-9]+", "-", efw2.plain(f"{e['last']} {e['first']}", "").lower()).strip("-")
    return f"{name}-{e['id']}"


def make_copies(folder: pathlib.Path, year: int, c: dict, people: list[dict], a, notes: list[str]) -> str:
    """The employees' PDFs. Returns what form they're on, for the worksheet."""
    kept, name = folder / "fw2-blank.pdf", f"fw2--{year}.pdf"
    form = pathlib.Path(a.form) if a.form else kept if kept.exists() else ROOT / "forms" / name
    if not form.is_file():
        notes.append(f"no employee copies: there's no blank form at {short(form)}. Download the {year} W-2 from "
                     f"https://www.irs.gov/pub/irs-prior/{name}")
        return "none"
    on = copies_w2.form_year(form)
    if on != year or year not in copies_w2.YEARS:
        notes.append(f"no employee copies: {short(form)} is the {on or 'unknown'} W-2, the figures are for {year} and "
                     f"this script knows the {max(copies_w2.YEARS)} form. irs.gov/w2 has only the newest; the {year} "
                     f"one is at https://www.irs.gov/pub/irs-prior/{name}")
        return "none"
    out = folder / "copies"
    out.mkdir(mode=0o700, exist_ok=True)
    for e in people:
        path = out / f"w2-{year}-{copy_name(e)}.pdf"
        copies_w2.write(form, c, e, path, a.font)
        path.chmod(0o600)
    if form.resolve() != kept.resolve():
        shutil.copyfile(form, kept)
    print(f"wrote {len(people)} employee copies in {short(out)}")
    return f"{year} W-2, {fingerprint(form)}"


def worksheet(year: int, c: dict, people: list[dict], about: list, problems: list, notes: list) -> str:
    out = [f"W-2s for {year}: {c['name'] or '(company name missing)'}", ""]
    out += [f"  {k + ':':<14}{v}" for k, v in about]
    out += ["", "STILL NEEDED before the wage file can be written"] + ([f"  - {p}" for p in problems] or ["  Nothing."])
    out += ["", "TO LOOK AT"] + ([f"  - {n}" for n in notes] or ["  Nothing."])
    out += ["", "NOT IN SLOWBOOKS' FIGURES: add under boxes if anyone has them",
            "  12TT  overtime premium under federal law (the \"half\" of time-and-a-half), new for 2026",
            "  12TP  cash tips, with 14b, the occupation code, new for 2026     7  Social Security tips",
            "  12TA  employer contributions to a child's Trump account, new for 2026",
            "  1     health insurance an S corporation pays for a shareholder with more than 2%, unless SlowBooks' payroll",
            "        has it as a benefit: then it's in box 1 already, and in box 14a below",
            "  10    dependent care benefits     11  nonqualified plans"]
    used = sorted({b for e in people for b, v in e["box"].items() if v} | {"1", "2", "3", "4", "5", "6"},
                  key=lambda b: (int(re.match(r"\d+", b)[0]), len(b), b))
    for e in people:
        out += ["", f"{e['who']}  (SlowBooks employee {e['id']}, SSN ending {e['last4'] or 'unknown'})"]
        out += [f"  box {b:<8}{e['box'].get(b, fig.D0):>14,.2f}{'   from inputs.json' if b in e['changed'] else ''}"
                for b in used if e["box"].get(b) or b in e["changed"] or len(b) == 1]
        out += [f"  13        {k.replace('_', ' ')}" for k in fig.FLAGS if e[k]]
        out += [f"  14a       {k} {v:,.2f}" for k, v in e["14a"].items()]
        for s in e["states"]:
            mark = "   from inputs.json" if {s["state"] + "16", s["state"] + "17"} & set(e["changed"]) else ""
            out.append(f"  {s['state']}        wages {s['wages']:,.2f}, withheld {s['tax']:,.2f}{mark}")
        out += [f"  local     {x['name']}: wages {x['wages']:,.2f}, withheld {x['tax']:,.2f}" for x in e["local"]]
    out += ["", f"All {len(people)} W-2s (the W-3, which SSA makes from the file)"]
    out += [f"  box {b:<8}{fig.total(people, b):>14,.2f}" for b in used]
    for st in STATES:
        if st in c["states"] and not STATES[st].problems(c["states"][st]):
            f = STATES[st].figures(c, people)
            out += ["", f"{st}: {STATES[st].REPORT}"]
            out += [f"  {k:<10}{v:>14,}" for k, v in f.items()]
    return "\n".join(out) + "\n"


def wage_file(folder: pathlib.Path, year: int, c: dict, people: list[dict]) -> None:
    """One file for SSA and the state. With more than one state, a file for SSA and one
    for each state, as their total records are laid out differently."""
    states = [m for st, m in STATES.items() if st in c["states"] and any(efw2.in_state(e, st) for e in people)]
    if len(states) < 2:
        files = [("", states[0] if states else None)]
    else:
        files = [("", None)] + [(f"-{m.STATE}", m) for m in states]
    ssns, made = ask_ssns(people), []
    for suffix, state in files:
        data = efw2.text(efw2.build(year, c, people, ssns, state))
        back = efw2.read_back(data)
        for box, v in back.items():
            if v != fig.total(people, box):
                sys.exit(f"box {box} in the file is {v}, not {fig.total(people, box)}: this is a bug, nothing was written")
        made.append((folder / f"w2-{year}-efw2{suffix}.txt", data, state))
    for path, data, state in made:
        private(path, data)
        print(f"wrote {short(path)}: {len(people)} W-2s, box 1 {back['1']:,.2f}, box 2 {back['2']:,.2f}"
              + (f", with {state.NAME}'s records" if state else ""))
    for other in sorted(set(folder.glob(f"w2-{year}-efw2*.txt")) - {path for path, _, _ in made}):
        print(f"check: {short(other)} is from before, not from this run: don't upload it by mistake")
    where = "" if not states else f", then the same file to {states[0].UPLOAD}" if len(states) == 1 else (
        ", then each state's own file to " + " and ".join(m.UPLOAD for m in states))
    print(f"{'It has' if len(made) == 1 else 'They have'} full Social Security numbers. Next: test it in AccuWage "
          f"Online, upload it to SSA's Business Services Online{where}")


def main():
    ap = argparse.ArgumentParser(prog="taxform w2", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("year", help="2026, or a folder with the year in its name")
    slowbooks.source_options(ap)
    ap.add_argument("--wage-file", action="store_true", help="write the file to upload (asks for each SSN)")
    ap.add_argument("--form", help="the blank W-2 (default: this folder's, else forms/fw2--YEAR.pdf)")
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
        print(f"read {len(data['w2'])} W-2s for {year}. You can revoke the token now")
        if not (folder / "inputs.json").exists():
            print(f"made {short(folder / 'inputs.json')} ({start_inputs(folder, year, data)}): "
                  "fill it in, then run this again without --from")
    elif a.company:
        ap.error("--company goes with --from")
    if not (folder / "slowbooks.json").exists():
        sys.exit(f"nothing read from SlowBooks in {short(folder)} yet: add --from and SlowBooks' URL")

    data, inputs = load(folder / "slowbooks.json"), folder / "inputs.json"
    if int(data["year"]) != year:
        sys.exit(f"{folder / 'slowbooks.json'} is for {data['year']}, not {year}")
    try:
        c, people, problems, notes = fig.figures(data, load(inputs) if inputs.exists() else {}, STATES)
    except fig.InputError as e:
        sys.exit(f"{inputs}: {e}")
    form = make_copies(folder, year, c, people, a, notes)
    about = [("Made", datetime.now().astimezone().isoformat(timespec="seconds")),
             ("Figures read", f"{data.get('read', 'unknown')} from {data.get('from', 'unknown')}"),
             ("SlowBooks", " ".join(filter(None, (data.get("slowbooks_version"), data.get("company_file"))))),
             ("Copies on", form), ("Script", script_version())]
    sheet = folder / f"w2-{year}-worksheet.txt"
    private(sheet, worksheet(year, c, people, about, problems, notes).encode())
    for n in notes:
        print("check:", n)
    for p in problems:
        print("needed:", p)
    print("wrote", short(sheet))
    if a.wage_file:
        if problems:
            sys.exit("the wage file wasn't written: see what's needed above")
        wage_file(folder, year, c, people)


if __name__ == "__main__":
    main()
