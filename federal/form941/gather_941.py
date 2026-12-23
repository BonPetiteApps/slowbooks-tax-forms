"""Put together what fill_941.py needs, from JSON saved out of SlowBooks' own API.

  gather_941.py --urls <SlowBooks address> <year> <quarter>
  gather_941.py <out.json> <saved.json> [<saved.json> ...]

First form: prints the three addresses to open in a browser where you are signed
in to SlowBooks as an administrator. Save each page as a .json file.
Second form: reads the saved files, in any order and under any names, and writes
out.json for fill_941.py.

  /api/tax-forms/941   the quarter's figures (required)
  /api/payroll         the pay runs: line 1 (employees paid for the pay period
                       that includes the 12th) and line 16 (liability by month)
  /api/settings        company name, address and EIN

It reads files only. It never contacts SlowBooks, needs no password or token,
and can't change anything. The saved payroll file lists everyone's pay: delete
it when you're done. out.json holds totals and the company's details, no
employee's name or pay.
"""
import argparse
import json
import sys
from datetime import date
from decimal import Decimal

PAYROLL_LIMIT = 500  # the most pay runs SlowBooks returns at once
D0 = Decimal("0")
# What the 941's line 12 is made of, paycheck by paycheck
TAXES = ("federal_tax", "ss_tax", "employer_ss_tax", "medicare_tax", "employer_medicare_tax")
COMPANY = {
    "name": "company_name", "address": "company_address1", "city": "company_city",
    "state": "company_state", "zip": "company_zip", "phone": "company_phone",
    "ein": "company_tax_id",
}


def urls(base: str, year: int, quarter: int) -> list[str]:
    base = base.rstrip("/")
    return [f"{base}/api/tax-forms/941?year={year}&quarter={quarter}",
            f"{base}/api/payroll?limit={PAYROLL_LIMIT}",
            f"{base}/api/settings"]


def kind(data) -> str | None:
    """Which of the three a saved file is, by what's in it."""
    if isinstance(data, list):
        return "payroll" if all(isinstance(r, dict) and "stubs" in r and "pay_date" in r
                                for r in data) else None
    if isinstance(data, dict):
        if "total_tax_liability" in data and "quarter" in data:
            return "form"
        if "company_name" in data:
            return "settings"
    return None


def month_liability(runs: list, year: int, quarter: int) -> list[Decimal]:
    """Tax liability for each month of the quarter, by pay date (line 16)."""
    first = quarter * 3 - 2
    months = [D0, D0, D0]
    for run in runs:
        paid = date.fromisoformat(run["pay_date"])
        if run["status"] != "processed" or paid.year != year or not first <= paid.month < first + 3:
            continue
        months[paid.month - first] += sum(
            (Decimal(str(s[t] or 0)) for s in run["stubs"] for t in TAXES), D0)
    return months


def employees_on_the_12th(runs: list, year: int, quarter: int) -> int:
    """Line 1: employees paid for the pay period that includes the 12th of the
    quarter's last month, whatever day they were paid."""
    twelfth = date(year, quarter * 3, 12)
    return len({
        s["employee_id"] for run in runs
        if run["status"] == "processed"
        and date.fromisoformat(run["period_start"]) <= twelfth <= date.fromisoformat(run["period_end"])
        for s in run["stubs"] if Decimal(str(s["gross_pay"] or 0)) > 0})


def gather(form: dict, runs: list | None, settings: dict | None) -> tuple[dict, list[str]]:
    year, quarter = int(form["year"]), int(form["quarter"])
    notes = []
    out = {"form": form, "company": {}, "month_liability": []}
    if settings is None:
        notes.append("no /api/settings file: put the company's details in your inputs file")
    else:
        out["company"] = {k: settings.get(v) or "" for k, v in COMPANY.items()}
    if runs is None:
        notes.append("no /api/payroll file: line 1 is SlowBooks' count of everyone paid in the "
                     "quarter, and line 16 has no months")
        return out, notes

    if len(runs) >= PAYROLL_LIMIT and min(r["pay_date"] for r in runs) >= f"{year}-{quarter*3-2:02d}-01":
        notes.append(f"the payroll file stops at {len(runs)} pay runs and may not reach back to "
                     "the start of the quarter: check lines 1 and 16")
    months = month_liability(runs, year, quarter)
    out["month_liability"] = [str(m) for m in months]
    total = Decimal(str(form["total_tax_liability"]))
    if sum(months, D0) != total:
        notes.append(f"the pay runs' taxes add to {sum(months, D0)} but SlowBooks' 941 says {total}. "
                     "Opening balances can't be split by month; otherwise save all three files "
                     "again at the same time")
    count = employees_on_the_12th(runs, year, quarter)
    out["line1"] = count
    if count != form["num_employees"]:
        notes.append(f"line 1: {count} paid for the pay period that includes "
                     f"{date(year, quarter*3, 12):%B %d}; SlowBooks counts {form['num_employees']} "
                     "paid at any time in the quarter")
    return out, notes


def main():
    if sys.argv[1:2] == ["--urls"]:
        ap = argparse.ArgumentParser(prog="gather_941.py --urls")
        ap.add_argument("base")
        ap.add_argument("year", type=int)
        ap.add_argument("quarter", type=int, choices=(1, 2, 3, 4))
        a = ap.parse_args(sys.argv[2:])
        print("\n".join(urls(a.base, a.year, a.quarter)))
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("saved", nargs="+")
    a = ap.parse_args()
    if a.out in a.saved:
        ap.error("the first name is the file to write; it can't also be a saved file")
    found = {}
    for path in a.saved:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f, parse_float=Decimal)
        except (OSError, ValueError) as e:
            ap.error(f"{path}: can't read it as JSON ({e})")
        k = kind(data)
        if k is None:
            ap.error(f"{path}: not one of the three SlowBooks pages (see --help)")
        if k in found:
            ap.error(f"{path}: a second {k} file; give one of each")
        found[k] = data
    if "form" not in found:
        ap.error("the /api/tax-forms/941 file is required")
    out, notes = gather(found["form"], found.get("payroll"), found.get("settings"))
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, default=str)
    for n in notes:
        print("check:", n)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
