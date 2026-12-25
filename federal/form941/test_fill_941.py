"""python -m unittest   (made-up figures only)"""
import json
import pathlib
import unittest
from decimal import Decimal as D

import form941  # noqa: F401  first: it sets the path the others are found on
import fill_941 as f
import gather_941 as g

EX = pathlib.Path(__file__).parent / "examples"


COMPANY = json.loads((EX / "941-2026-Q1" / "inputs.json").read_text())["company"]


def load(name):
    return json.loads((EX / "api" / f"{name}.json").read_text(), parse_float=D)


def build(**inputs):
    data = g.gather(load("tax-forms-941"), load("payroll"))
    inputs = {"deposit_schedule": "monthly", "deposits": "3582.39", "company": COMPANY, **inputs}
    vals, warn = f.build_values(data, inputs)
    fields = {**f.AMOUNT_FIELDS, **f.MONTH_FIELDS}
    return {k: vals.get(a, "") + "." + vals.get(b, "") for k, (a, b) in fields.items()}, warn


class Inputs(unittest.TestCase):
    def test_all_used_says_nothing(self):
        self.assertEqual(build()[1], [])

    def test_unknown_and_worked_out_lines_are_said(self):
        got, warn = build(lines={"15$": "1234", "15": "56", "f1_57": "98765"}, sigher={"name": "x"})
        self.assertEqual(len(warn), 4)
        self.assertEqual(got["15"], ".")

    def test_overpayment_fills_15(self):
        got, _ = build(deposits="4000.00")
        self.assertEqual((got["14"], got["15"]), (".", "417.61"))

    def test_one_month_can_be_overridden(self):
        got, warn = build(lines={"16m2": "1000"})
        self.assertEqual([got[f"16m{i}"] for i in (1, 2, 3)], ["1,275.73", "1,000.00", "1,153.33"])
        self.assertTrue(any("line 16" in w for w in warn))

    def test_old_names_say_the_new_one(self):
        _, warn = build(signer_name="x")
        self.assertEqual(len(warn), 1)
        self.assertIn('"signer": {"name"', warn[0])

    def test_unknown_name_in_a_group_is_said(self):
        self.assertEqual(len(build(signer={"nmae": "x"}, company={**COMPANY, "town": "y"})[1]), 2)

    def test_null_is_the_same_as_left_out(self):
        for blank in (None, "", " "):
            self.assertEqual(build(**dict.fromkeys(("overpayment", "trade_name", "signer", "designee", "lines"), blank)),
                             build())
            self.assertEqual(build(lines={"8": blank}, designee={"name": blank}), build())
        self.assertIn("company city not given", build(company={**COMPANY, "city": None})[1][0])

    def test_starter_file_is_all_blank(self):
        self.assertEqual(f.build_values(g.gather(load("tax-forms-941"), load("payroll")), f.STARTER),
                         f.build_values(g.gather(load("tax-forms-941"), load("payroll")), {}))

    def test_amounts_as_people_type_them(self):
        self.assertEqual(build(deposits="$4,000.00")[0]["15"], "417.61")
        for bad in ("12.3.4", "x", "NaN"):
            with self.assertRaises(f.InputError):
                build(deposits=bad)

    def test_wrong_choice_or_shape_is_said(self):
        for bad in ({"deposit_schedule": "weekly"}, {"overpayment": "bank"}, {"signer": "Me"}):
            with self.assertRaises(f.InputError):
                build(**bad)

    def test_labels_name_only_what_can_be_set(self):
        got = f.labels()
        for k, (dollars, _) in f.AMOUNT_FIELDS.items():
            want = "deposits" if k == "13" else "++" if k in f.WORKED_OUT else f"{k} $$"
            self.assertEqual(got[dollars], want)
        for label in f.TEXT_LABELS.values():
            group, _, name = label.partition(".")
            if name:
                self.assertIn(name, f.GROUPS[group])


if __name__ == "__main__":
    unittest.main()
