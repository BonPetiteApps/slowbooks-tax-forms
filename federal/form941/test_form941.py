"""taxform's own Python -m unittest   (made-up figures only)"""
import json
import pathlib
import tempfile
import unittest

import form941 as m  # first: it sets the path the others are found on
import fill_941
import gather_941
import worksheet_941
from test_gather_941 import load


class Folders(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)

    def quarter(self, name, inputs=None):
        d = self.dir / name
        d.mkdir()
        if inputs:
            (d / "inputs.json").write_text(json.dumps(inputs))
        return d

    def test_which_folder(self):
        self.assertEqual(m.folder_for("2027-q1"), (m.FILINGS / "941-2027-Q1", 2027, 1))
        self.assertEqual(m.folder_for("/x/941-2027-Q3")[1:], (2027, 3))
        for bad in ("2027", "2027-Q5", "2027-Q12", "rep"):
            with self.assertRaises(SystemExit):
                m.folder_for(bad)

    def test_first_folder_starts_blank(self):
        d = self.quarter("941-2027-Q1")
        self.assertEqual(m.start_inputs(d, (2027, 1)), "blank")
        self.assertEqual(json.loads((d / "inputs.json").read_text()), fill_941.STARTER)

    def test_next_quarter_carries_over_what_stays(self):
        self.quarter("941-2026-Q3", {"trade_name": "old"})
        self.quarter("941-2027-Q2", {"trade_name": "later"})
        self.quarter("941-2026-Q4", {"deposits": "9", "overpayment": "refund", "lines": {"8": "1"},
                                     "deposit_schedule": "monthly", "signer": {"name": "A"}})
        d = self.quarter("941-2027-Q1")
        self.assertIn("941-2026-Q4", m.start_inputs(d, (2027, 1)))
        self.assertEqual(json.loads((d / "inputs.json").read_text()),
                         {"deposits": "", "overpayment": "", "lines": {}, "deposit_schedule": "monthly",
                          "signer": {"name": "A"}})

    def test_one_back_is_kept(self):
        f = self.dir / "a.pdf"
        self.assertFalse(m.set_aside(f))
        f.write_text("1")
        self.assertTrue(m.set_aside(f))
        self.assertEqual((self.dir / "a-previous.pdf").read_text(), "1")


class Worksheet(unittest.TestCase):
    def test_every_line_says_where_it_came_from(self):
        data = gather_941.gather(load("tax-forms-941"), load("payroll"))
        inp = {"deposits": "4000", "deposit_schedule": "monthly", "lines": {"3": "1165.00"}}
        got = {k: (v, s) for k, v, s in worksheet_941.rows(data, inp, fill_941.build_values(data, inp)[0])}
        self.assertLessEqual(set(fill_941.AMOUNT_FIELDS) | {"1", "16m1", "16m2", "16m3", "16 total"}, set(got))
        self.assertEqual(got["2"], ("15,800.00", "SlowBooks: total_wages"))
        self.assertEqual(got["3"], ("1,165.00",
                                    'inputs.json: lines "3" (SlowBooks federal_income_tax_withheld is 1164.99)'))
        self.assertEqual(dict(worksheet_941.texts(fill_941.build_values(data, {"company": {"ein": "000000000"}})[0]))
                         ["company.ein"], "00-0000000")
        self.assertEqual(got["13"], ("4,000.00", "inputs.json: deposits"))


if __name__ == "__main__":
    unittest.main()
