"""Works out what the 941 needs from SlowBooks, and what to keep of it.

  /api/tax-forms/941   the quarter's figures
  /api/payroll         the pay runs, only for line 1 (employees paid for the pay period
                       that includes the 12th) and line 16 (liability by month), which
                       the 941 figures don't have

read() returns the 941 figures plus a total per pay run. Employees' names and pay
are used in memory and never kept.
"""
from datetime import date, datetime
from decimal import Decimal

PAGE = 50  # pay runs asked for at a time, newest first
D0 = Decimal("0")
# What the 941's line 12 is made of, paycheck by paycheck
TAXES = ("federal_tax", "ss_tax", "employer_ss_tax", "medicare_tax", "employer_medicare_tax")


def quarter_start(year: int, quarter: int) -> date:
    return date(year, quarter * 3 - 2, 1)


def twelfth(year: int, quarter: int) -> date:
    """The 12th of the quarter's last month: line 1's day."""
    return date(year, quarter * 3, 12)


def pay_runs(books, year: int, quarter: int) -> list[dict]:
    """The pay runs back to the start of the quarter, and no further than the page
    that reaches it."""
    runs, skip = {}, 0
    while True:
        page = books.get("/api/payroll", skip=skip, limit=PAGE)
        runs.update((r["id"], r) for r in page)
        if len(page) < PAGE or page[-1]["pay_date"] < quarter_start(year, quarter).isoformat():
            return list(runs.values())
        skip += PAGE


def keep(runs: list, year: int, quarter: int) -> list[dict]:
    """One line of totals per processed pay run that lines 1 or 16 use."""
    out = []
    for r in sorted(runs, key=lambda r: (r["pay_date"], r["id"])):
        paid = date.fromisoformat(r["pay_date"])
        in_quarter = paid.year == year and (paid.month - 1) // 3 + 1 == quarter
        if r["status"] != "processed" or not (in_quarter or covers_12th(r, year, quarter)):
            continue
        taxes = {t: sum((Decimal(str(s[t] or 0)) for s in r["stubs"]), D0) for t in TAXES}
        out.append({"id": r["id"], "period_start": r["period_start"], "period_end": r["period_end"],
                    "pay_date": r["pay_date"], "in_quarter": in_quarter,
                    **{t: str(v) for t, v in taxes.items()}, "total": str(sum(taxes.values(), D0))})
    return out


def covers_12th(run: dict, year: int, quarter: int) -> bool:
    return (date.fromisoformat(run["period_start"]) <= twelfth(year, quarter)
            <= date.fromisoformat(run["period_end"]))


def employees_on_the_12th(runs: list, year: int, quarter: int) -> int:
    """Line 1: employees paid for the pay period that includes the 12th of the
    quarter's last month, whatever day they were paid."""
    return len({s["employee_id"] for r in runs
                if r["status"] == "processed" and covers_12th(r, year, quarter)
                for s in r["stubs"] if Decimal(str(s["gross_pay"] or 0)) > 0})


def month_liability(kept: list, year: int, quarter: int) -> list[Decimal]:
    """Tax liability for each month of the quarter, by pay date (line 16)."""
    months = [D0, D0, D0]
    for r in kept:
        if r["in_quarter"]:
            months[date.fromisoformat(r["pay_date"]).month - (quarter * 3 - 2)] += Decimal(r["total"])
    return months


def gather(form: dict, runs: list) -> dict:
    year, quarter = int(form["year"]), int(form["quarter"])
    kept = keep(runs, year, quarter)
    return {"form": form, "line1": employees_on_the_12th(runs, year, quarter),
            "month_liability": [str(m) for m in month_liability(kept, year, quarter)],
            "pay_runs": kept}


def read(books, year: int, quarter: int) -> dict:
    form = books.get("/api/tax-forms/941", year=year, quarter=quarter)
    data = gather(form, pay_runs(books, year, quarter))
    version = books.get("/health").get("version")
    return {"read": datetime.now().astimezone().isoformat(timespec="seconds"),
            "from": books.base, "company_file": books.served, "slowbooks_version": version,
            "requests": books.asked, **data}


def notes(data: dict) -> list[str]:
    """What to look at in the figures themselves."""
    form, out = data["form"], []
    total, months = Decimal(str(form["total_tax_liability"])), sum(map(Decimal, data["month_liability"]), D0)
    if months != total:
        out.append(f"the pay runs' taxes add to {months} but SlowBooks' 941 says {total}. Opening balances "
                   "can't be split by month: set 16m1 to 16m3 under lines")
    if "line_1_employees" in form:  # SlowBooks 2.33.4 on works out line 1 too
        if data["line1"] != form["line_1_employees"]:
            out.append(f"line 1: {data['line1']} by the pay runs, but SlowBooks says {form['line_1_employees']}")
        if form.get("line_1_opening_employees"):
            out.append(f"line 1: {form['line_1_opening_employees']} more had wages in the opening balances, which don't say "
                       "when they were paid. Set 1 under lines if they belong on it")
    elif data["line1"] != form["num_employees"]:
        day = twelfth(int(form["year"]), int(form["quarter"]))
        out.append(f"line 1: {data['line1']} paid for the pay period that includes {day:%B %d}; SlowBooks "
                   f"counts {form['num_employees']} paid at any time in the quarter")
    return out
