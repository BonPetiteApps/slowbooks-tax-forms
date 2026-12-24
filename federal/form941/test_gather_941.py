"""taxform's own Python -m unittest   (made-up figures only)"""
import json
import pathlib
import unittest
from decimal import Decimal as D

import gather_941 as g

EX = pathlib.Path(__file__).parent / "examples" / "api"


def load(name):
    return json.loads((EX / f"{name}.json").read_text(), parse_float=D)


def run(start, end, paid, *emps, status="processed", gross=100, id=1):
    return {"id": id, "period_start": start, "period_end": end, "pay_date": paid, "status": status,
            "stubs": [{"employee_id": e, "gross_pay": gross, **{t: 1 for t in g.TAXES}} for e in emps]}


class Books:
    """Answers /api/payroll the way SlowBooks does: newest first, in pages."""
    def __init__(self, runs):
        self.runs, self.reads = sorted(runs, key=lambda r: r["pay_date"], reverse=True), 0

    def get(self, path, skip, limit):
        self.reads += 1
        return self.runs[skip:skip + limit]


class Gather(unittest.TestCase):
    def test_example(self):
        out = g.gather(load("tax-forms-941"), load("payroll"))
        self.assertEqual(out["month_liability"], ["1275.73", "1153.33", "1153.33"])
        self.assertEqual(out["line1"], 1)
        self.assertEqual(sum(D(r["total"]) for r in out["pay_runs"]), D("3582.39"))
        self.assertEqual(len(g.notes(out)), 1)  # only the line 1 difference

    def test_no_names_or_pay_kept(self):
        kept = json.dumps(g.gather(load("tax-forms-941"), load("payroll")), default=str)
        for word in ("Jordan", '"stubs"', "employee_name", "employee_id", "gross_pay", "net_pay"):
            self.assertNotIn(word, kept)

    def test_months_go_by_pay_date_not_period(self):
        runs = [run("2026-01-16", "2026-01-31", "2026-02-05", 1),
                run("2025-12-16", "2025-12-31", "2026-01-05", 1),
                run("2026-03-16", "2026-03-31", "2026-04-05", 1)]  # paid next quarter
        self.assertEqual(g.month_liability(g.keep(runs, 2026, 1), 2026, 1), [D(5), D(5), D(0)])

    def test_line_1(self):
        runs = [run("2026-03-01", "2026-03-15", "2026-04-02", 1, 2),  # paid later: still counts
                run("2026-03-09", "2026-03-15", "2026-03-20", 2),     # same person, second run
                run("2026-03-16", "2026-03-31", "2026-03-31", 3),     # after the 12th
                run("2026-03-01", "2026-03-15", "2026-03-15", 4, status="draft"),
                run("2026-03-01", "2026-03-15", "2026-03-15", 5, gross=0)]
        self.assertEqual(g.employees_on_the_12th(runs, 2026, 1), 2)

    def test_run_paid_later_is_kept_but_not_on_line_16(self):
        kept = g.keep([run("2026-03-01", "2026-03-15", "2026-04-02", 1)], 2026, 1)
        self.assertEqual([r["in_quarter"] for r in kept], [False])
        self.assertEqual(sum(g.month_liability(kept, 2026, 1)), 0)

    def test_drafts_and_other_years_left_out(self):
        runs = [run("2026-01-01", "2026-01-31", "2026-01-31", 1, status="draft"),
                run("2025-01-01", "2025-01-31", "2025-01-31", 1)]
        self.assertEqual(g.keep(runs, 2026, 1), [])

    def test_mismatch_is_said(self):
        self.assertIn("add to", g.notes(g.gather(load("tax-forms-941"), load("payroll")[1:]))[0])

    def test_line_1_from_slowbooks(self):
        out = g.gather(load("tax-forms-941"), load("payroll"))
        out["form"].update(line_1_employees=1, line_1_opening_employees=0)  # 2.33.4 on
        self.assertEqual(g.notes(out), [])
        out["form"].update(line_1_employees=2, line_1_opening_employees=1)
        self.assertEqual([n.split(",")[0] for n in g.notes(out)], ["line 1: 1 by the pay runs", "line 1: 1 more had wages in the opening balances"])

    def test_reads_back_to_the_quarter_and_stops(self):
        runs = [run("2026-01-01", "2026-01-31", f"2026-{1 + n // 28:02d}-{1 + n % 28:02d}", 1, id=n) for n in range(80)]
        runs += [run("2020-01-01", "2020-01-31", "2020-01-31", 1, id=1000 + n) for n in range(200)]
        books = Books(runs)
        self.assertLessEqual({r["id"] for r in runs[:80]}, {r["id"] for r in g.pay_runs(books, 2026, 1)})
        self.assertEqual(books.reads, 2)
        self.assertEqual(g.pay_runs(Books([]), 2026, 1), [])


if __name__ == "__main__":
    unittest.main()
