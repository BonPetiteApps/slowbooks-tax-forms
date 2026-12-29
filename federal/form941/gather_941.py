"""Reads what the 941 needs from SlowBooks: /api/tax-forms/941, the quarter's figures.

Since 2.34.0 they include line 1's employees, line 16's months and the company, so no
pay run or employee is ever read.
"""
import sys
from datetime import datetime
from decimal import Decimal

D0 = Decimal("0")
NEEDS = ("line_1_employees", "month_liability", "opening_liability")


def gather(form: dict) -> dict:
    return {"form": form, "line1": form["line_1_employees"],
            "month_liability": [str(m) for m in form["month_liability"]]}


def read(books, year: int, quarter: int) -> dict:
    form = books.get("/api/tax-forms/941", year=year, quarter=quarter)
    version = books.get("/health").get("version")
    if any(k not in form for k in NEEDS):
        sys.exit(f"SlowBooks {version} doesn't give the tax by month (line 16). Update to 2.34.0 or later")
    return {"read": datetime.now().astimezone().isoformat(timespec="seconds"),
            "from": books.base, "company_file": books.served, "slowbooks_version": version,
            "requests": books.asked, **gather(form)}


def notes(data: dict) -> list[str]:
    """What to look at in the figures themselves."""
    form, out = data["form"], []
    total, months = Decimal(str(form["total_tax_liability"])), sum(map(Decimal, data["month_liability"]), D0)
    opening = Decimal(str(form.get("opening_liability") or 0))
    if opening:
        out.append(f"line 16: {opening} of the tax is from opening balances, which don't say when it was paid. "
                   "Set 16m1 to 16m3 under lines")
    if months + opening != total:
        out.append(f"line 16: the months{' and opening balances' if opening else ''} add to {months + opening} "
                   f"but SlowBooks' 941 says {total}")
    if form.get("line_1_opening_employees"):
        out.append(f"line 1: {form['line_1_opening_employees']} more had wages in the opening balances, which don't say "
                   "when they were paid. Set 1 under lines if they belong on it")
    return out
