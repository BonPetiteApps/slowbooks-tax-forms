"""taxform's own Python -m unittest   (made-up figures only)"""
import json
import pathlib
import unittest
from decimal import Decimal as D

import gather_941 as g

EX = pathlib.Path(__file__).parent / "examples" / "api"


def load(name):
    return json.loads((EX / f"{name}.json").read_text(), parse_float=D)


class Books:
    base, served = "http://localhost:3001", None

    def __init__(self, form, version="2.34.0"):
        self.answers, self.asked = {"/api/tax-forms/941": form, "/health": {"version": version}}, []

    def get(self, path, **query):
        self.asked.append(path)
        return self.answers[path]


class Gather(unittest.TestCase):
    def test_reads_only_the_figures(self):
        books = Books(load("tax-forms-941"))
        out = g.read(books, 2026, 1)
        self.assertEqual(books.asked, ["/api/tax-forms/941", "/health"])  # both open to a read-only tax pack token
        self.assertEqual((out["line1"], out["month_liability"]), (1, ["1275.73", "1153.33", "1153.33"]))
        self.assertEqual(g.notes(out), [])

    def test_old_slowbooks_is_told_to_update(self):
        form = load("tax-forms-941")
        del form["month_liability"]
        with self.assertRaisesRegex(SystemExit, "2.33.5.*2.34.0"):
            g.read(Books(form, "2.33.5"), 2026, 1)

    def test_opening_balances_are_said(self):
        form = load("tax-forms-941")
        form.update(month_liability=[D(0), D("1153.33"), D("1153.33")], opening_liability=D("1275.73"), line_1_opening_employees=1)
        self.assertEqual([n.split(":")[0] for n in g.notes(g.gather(form))], ["line 16", "line 1"])

    def test_mismatch_is_said(self):
        form = load("tax-forms-941")
        form["month_liability"][0] -= 1
        self.assertIn("add to 3581.39", g.notes(g.gather(form))[0])


if __name__ == "__main__":
    unittest.main()
