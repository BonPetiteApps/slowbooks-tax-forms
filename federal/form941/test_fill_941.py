"""python -m unittest   (made-up figures only)"""
import json
import pathlib
import unittest
from decimal import Decimal as D

import fill_941 as f
import gather_941 as g

EX = pathlib.Path(__file__).parent / "examples"


def load(name):
    return json.loads((EX / f"{name}.example.json").read_text(), parse_float=D)


def build(**inputs):
    data, _ = g.gather(load("941-figures"), load("payroll"), load("settings"))
    vals, warn = f.build_values(data, {"deposit_schedule": "monthly", "deposits": "3582.39", **inputs})
    fields = {**f.AMOUNT_FIELDS, **f.MONTH_FIELDS}
    return {k: vals.get(a, "") + "." + vals.get(b, "") for k, (a, b) in fields.items()}, warn


class Inputs(unittest.TestCase):
    def test_all_used_says_nothing(self):
        self.assertEqual(build()[1], [])

    def test_unknown_and_worked_out_lines_are_said(self):
        got, warn = build(lines={"15$": "1234", "15": "56", "f1_57": "98765"}, sigher_name="x")
        self.assertEqual(len(warn), 4)
        self.assertEqual(got["15"], ".")

    def test_overpayment_fills_15(self):
        got, _ = build(deposits="4000.00")
        self.assertEqual((got["14"], got["15"]), (".", "417.61"))

    def test_one_month_can_be_overridden(self):
        got, warn = build(lines={"16m2": "1000"})
        self.assertEqual([got[f"16m{i}"] for i in (1, 2, 3)], ["1,275.73", "1,000.00", "1,153.33"])
        self.assertTrue(any("line 16" in w for w in warn))


if __name__ == "__main__":
    unittest.main()
