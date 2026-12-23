"""python3 -m unittest   (made-up figures only)"""
import json
import pathlib
import unittest
from decimal import Decimal as D

import gather_941 as g

EX = pathlib.Path(__file__).parent / "examples"


def load(name):
    return json.loads((EX / f"{name}.example.json").read_text(), parse_float=D)


def run(start, end, paid, *emps, status="processed", gross=100):
    return {"period_start": start, "period_end": end, "pay_date": paid, "status": status,
            "stubs": [{"employee_id": e, "gross_pay": gross, **{t: 1 for t in g.TAXES}} for e in emps]}


class Gather(unittest.TestCase):
    def test_example(self):
        out, notes = g.gather(load("941-figures"), load("payroll"), load("settings"))
        self.assertEqual(out["month_liability"], ["1275.73", "1153.33", "1153.33"])
        self.assertEqual(out["line1"], 1)
        self.assertEqual(out["company"]["city"], "Anytown")
        self.assertEqual(len(notes), 1)  # only the line 1 difference

    def test_no_names_or_pay_in_output(self):
        out, _ = g.gather(load("941-figures"), load("payroll"), load("settings"))
        self.assertNotIn("Jordan", json.dumps(out, default=str))
        self.assertNotIn('"stubs"', json.dumps(out, default=str))

    def test_months_go_by_pay_date_not_period(self):
        runs = [run("2026-01-16", "2026-01-31", "2026-02-05", 1),
                run("2025-12-16", "2025-12-31", "2026-01-05", 1),
                run("2026-03-16", "2026-03-31", "2026-04-05", 1)]  # paid next quarter
        self.assertEqual(g.month_liability(runs, 2026, 1), [D(5), D(5), D(0)])

    def test_line_1(self):
        runs = [run("2026-03-01", "2026-03-15", "2026-04-02", 1, 2),  # paid later: still counts
                run("2026-03-09", "2026-03-15", "2026-03-20", 2),     # same person, second run
                run("2026-03-16", "2026-03-31", "2026-03-31", 3),     # after the 12th
                run("2026-03-01", "2026-03-15", "2026-03-15", 4, status="draft"),
                run("2026-03-01", "2026-03-15", "2026-03-15", 5, gross=0)]
        self.assertEqual(g.employees_on_the_12th(runs, 2026, 1), 2)

    def test_drafts_and_other_years_left_out_of_months(self):
        runs = [run("2026-01-01", "2026-01-31", "2026-01-31", 1, status="draft"),
                run("2025-01-01", "2025-01-31", "2025-01-31", 1)]
        self.assertEqual(sum(g.month_liability(runs, 2026, 1)), 0)

    def test_mismatch_is_said(self):
        _, notes = g.gather(load("941-figures"), load("payroll")[1:], load("settings"))
        self.assertTrue(any("add to" in n for n in notes))

    def test_figures_alone(self):
        out, notes = g.gather(load("941-figures"), None, None)
        self.assertNotIn("line1", out)
        self.assertEqual(len(notes), 2)

    def test_kinds(self):
        self.assertEqual([g.kind(load(n)) for n in ("941-figures", "payroll", "settings")],
                         ["form", "payroll", "settings"])
        self.assertIsNone(g.kind({"detail": "Not authenticated"}))


if __name__ == "__main__":
    unittest.main()
