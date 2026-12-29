"""taxform's own Python -m unittest   (made-up figures only)"""
import contextlib
import copy
import io
import json
import pathlib
import shutil
import tempfile
import unittest
from decimal import Decimal as D
from unittest import mock

import form940 as m  # first: it sets the path the others are found on
import fill_940 as f
from filing import load

EXAMPLE = pathlib.Path(__file__).parent / "examples" / "940-2026"
FORM = m.ROOT / "forms" / "f940.pdf"


class Case(unittest.TestCase):
    def setUp(self):
        self.data, self.inp = load(EXAMPLE / "slowbooks.json"), load(EXAMPLE / "inputs.json")

    def out(self):
        return f.work_out(self.data, f.tidy(copy.deepcopy(self.inp)))

    def lines(self, *want):
        got = self.out()["lines"]
        return [str(got[k]) if k in got else None for k in want]

    def warned(self):
        return "\n".join(self.out()["warn"])

    def state(self, **su):
        self.inp["state_unemployment"].update(su)


class Lines(Case):
    def test_the_example(self):
        w = self.out()
        self.assertEqual({k: str(v) for k, v in w["lines"].items()}, {
            "3": "77856.78", "4": "1200.00", "5": "57456.78", "6": "58656.78", "7": "19200.00", "8": "115.20",
            "12": "115.20", "13": "96.00", "14": "19.20", "15a": "0"})
        self.assertEqual((w["ticks"], w["warn"], w["steps"]), ({"fringe"}, [], []))

    def test_the_instructions_own_example(self):
        """Joan, Sara and John: $68,000 paid, $4,500 of it exempt."""
        self.data["form"].update(total_payments=68000, exempt_payments=47000, futa_taxable_wages=21000,
                                 total_futa_tax=126)
        self.data["split"] = m.split([{"box5_medicare_wages": x} for x in (42000, 7500, 14000)])
        self.assertEqual(self.lines("4", "5", "6", "7", "8"), ["4500", "42500", "47000", "21000", "126.00"])

    def test_when_the_w2s_do_not_tell_the_split(self):
        for split in (None, {"taxable": "1", "over_base": "5"}):
            self.data["split"] = split
            self.assertEqual(self.lines("4", "5", "7"), ["0", "58656.78", "19200.00"])
            self.assertIn("lines 4 and 5: SlowBooks has them as one", self.warned())
        self.inp["lines"] = {"4": "1,200"}
        self.assertEqual(self.lines("4", "5", "7"), ["1200", "57456.78", "19200.00"])
        self.assertEqual(self.warned(), "")

    def test_exempt_payments_need_a_reason(self):
        self.inp["exempt"] = []
        self.assertIn("say what it was under exempt", self.warned())
        self.data["form"]["line_4_boxes"] = [{"box": "4a", "amount": 700}, {"box": "4c", "amount": 500}, {"box": "4b", "amount": 0}]
        self.assertEqual((self.out()["ticks"], self.warned()), ({"fringe", "retirement"}, ""))  # SlowBooks 2.34.0 on
        self.inp["exempt"] = ["health"]
        with self.assertRaisesRegex(f.InputError, "group_life"):
            self.out()

    def test_adding_to_lines_3_and_4_leaves_the_tax(self):
        self.inp["lines"] = {"3": "78856.78", "4": "2200"}  # $1,000 more health insurance, not in SlowBooks
        self.assertEqual(self.lines("5", "7", "8"), ["57456.78", "19200.00", "115.20"])
        self.assertEqual(self.warned(), "")
        self.inp["lines"] = {"3": "78856.78"}
        self.assertIn("line 7 is 20,200.00 but SlowBooks", self.warned())

    def test_the_paychecks_tax_is_compared(self):
        self.data["form"]["total_futa_tax"] = D("115.23")  # rounding
        self.assertEqual(self.warned(), "")
        self.data["form"]["total_futa_tax"] = 1152  # paychecks at 6.0%
        self.assertIn("more than rounding", self.warned())

    def test_overpaid(self):
        self.inp["deposits"] = "$120"
        w = self.out()
        self.assertEqual((str(w["lines"]["14"]), str(w["lines"]["15a"])), ("0", "4.80"))
        self.assertIn("apply", w["ticks"])
        self.inp["overpayment"] = "refund"
        self.assertIn("refund", self.out()["ticks"])

    def test_small_and_large_balances(self):
        self.inp["deposits"] = "114.50"
        self.assertIn("under $1", self.warned())
        self.state(covers="none")
        self.assertIn("has to be deposited electronically", self.warned())


class StateTax(Case):
    def test_not_said(self):
        self.inp["state_unemployment"] = {}
        self.assertIn("line 1 is blank", self.warned())
        self.assertIn('taken as "all"', self.warned())

    def test_none_of_the_wages(self):
        self.inp["state_unemployment"] = {"covers": "none"}
        self.assertEqual(self.lines("9", "10", "11", "12"), ["1036.80", None, None, "1152.00"])
        self.assertEqual(self.lines("16a", "16b", "16c", "16d", "17"), ["600.0", "360.0", "192.0", "0.00", "1152.00"])
        self.assertNotIn("line 1 is blank", self.warned())  # rightly blank

    def test_the_instructions_worksheet(self):
        """Jill, Tom and Jack, from the 2026 instructions."""
        ten, steps = f.line_10(D(21000), {"paid_on_time": "100", "paid_late": "78",
                                          "rates": [{"rate": "4.1%", "wages": "8,000"}]})
        self.assertEqual(ten, D("859.80"))
        self.assertEqual({k: f"{v:.2f}" for k, v in steps}, {
            "1": "1134.00", "2": "100.00", "3": "104.00", "4": "204.00", "5d": "70.20", "6": "274.20", "7": "859.80"})

    def test_worksheet_stops_early(self):
        self.assertEqual(f.line_10(D(1000), {"paid_on_time": "54"})[0], 0)
        self.assertEqual(f.line_10(D(1000), {"paid_on_time": "4", "rates": [{"rate": "0.004", "wages": 1000}]})[0], 0)
        self.assertEqual(f.line_10(D(1000), {"paid_on_time": "0", "rates": [{"rate": "6%", "wages": 1000}]})[0], 54)

    def test_some_of_the_wages(self):
        self.state(covers="some")
        with self.assertRaisesRegex(f.InputError, "paid_on_time"):
            self.out()
        self.state(paid_on_time="122", rates=[{"rate": "1%", "wages": "12200"}])  # 7,000 of an officer's left out
        self.assertEqual(self.lines("10", "12"), ["378.00", "493.20"])
        self.assertIsNone(self.lines("17")[0])

    def test_paid_late_needs_the_worksheet_too(self):
        self.state(paid_late="192", paid_on_time="0", rates=[{"rate": "0.01", "wages": "19200"}])
        self.assertEqual(self.lines("10"), ["19.20"])  # a tenth of what was late

    def test_rates(self):
        self.assertEqual((f.rate("1.3%"), f.rate("0.013")), (D("0.013"), D("0.013")))
        for bad in ("1.3", "-1%", "x"):
            with self.assertRaises(f.InputError):
                f.rate(bad)

    def test_schedule_a_is_said(self):
        self.state(states=["ID", "WA"])
        self.assertIn("1b", self.out()["ticks"])
        self.assertIn("Schedule A", self.warned())
        self.state(states=["CA"])
        self.data["form"].update(credit_reduction_state="CA", credit_reduction_rate="0.015", credit_reduction="288.00")
        self.assertEqual(self.lines("11", "12"), ["288.00", "403.20"])
        self.assertIn("2", self.out()["ticks"])
        self.assertIn("CA: a credit reduction state needs Schedule A", self.warned())

    def test_states(self):
        for bad in (["Idaho"], [1], {"ID": 1}):
            self.state(states=bad)
            with self.assertRaises(f.InputError):
                self.out()


class Quarters(Case):
    def test_only_over_500_and_the_last_takes_the_rounding(self):
        self.data["form"].update(total_payments="100000.05", exempt_payments=0, futa_taxable_wages="100000.05",
                                 total_futa_tax="600.02")
        self.data.update(split={"taxable": "100000.05", "over_base": 0}, quarters=["200.01", "150", "0", "250.01"])
        self.assertEqual(self.lines("16a", "16b", "16c", "16d", "17"), ["200.01", "150", "0", "249.99", "600.00"])
        self.inp["exempt"] = []
        self.assertNotIn("16d", self.warned())
        self.data["quarters"][3] = 5
        self.assertIn("line 16d is", self.warned())


class Boxes(Case):
    def test_zeros_are_blank_and_the_name_is_on_each_page(self):
        vals, _ = f.build_values(self.data, self.inp)
        for k in ("9", "10", "11", "15a", "16a", "17"):
            self.assertNotIn(f.AMOUNT_FIELDS[k][0], vals)
        self.assertEqual([vals[x] for x in f.AMOUNT_FIELDS["3"]], ["77,856", "78"])
        self.assertEqual({vals[x] for x in f.TEXT["name"] + f.TEXT["v_name"]}, {"Maple Street Rentals Inc"})
        self.assertEqual(vals[f.TEXT["address"][0]], "1 Example Rd Suite 4")
        self.assertEqual([vals[f.TEXT[k][0]] for k in ("1a_1", "1a_2")], ["I", "D"])

    def test_the_voucher_only_for_a_check(self):
        for deposits, there in (("96", True), ("115.20", False), ("114.90", False)):
            self.inp["deposits"] = deposits
            vals, _ = f.build_values(self.data, self.inp)
            self.assertEqual(any(k.startswith(f.P3) for k in vals), there, deposits)

    def test_typos_are_said(self):
        self.inp.update(depositts="1", lines={"8": "5", "99": "1"})
        self.inp["signer"]["nmae"] = "x"
        said = self.warned()
        for word in ("'depositts'", "line 8 in the inputs", "'99' under lines", "'nmae' under signer"):
            self.assertIn(word, said)

    @unittest.skipUnless(FORM.exists(), "needs forms/f940.pdf")
    def test_every_box_is_on_the_form_once(self):
        fields = m.formfill.PdfReader(FORM).get_fields()
        amounts = [x for pair in (*f.AMOUNT_FIELDS.values(), f.VOUCHER_AMOUNT) for x in pair]
        mapped = amounts + [x for v in f.TEXT.values() for x in v] + [x for x, _ in f.CHECKS.values()]
        self.assertEqual(len(mapped), len(set(mapped)))
        self.assertLessEqual(set(mapped), set(fields))
        self.assertEqual(m.formfill.form_year(str(FORM), r"940 for (\d{4})"), f.YEAR)


class Command(Case):
    def folder(self, name="940-2026"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = pathlib.Path(tmp.name) / name
        shutil.copytree(EXAMPLE, d, ignore=lambda _, names: [n for n in names if n not in ("inputs.json", "slowbooks.json")])
        return d

    @unittest.skipUnless(FORM.exists(), "needs forms/f940.pdf")
    def test_the_whole_command(self):
        d, said = self.folder(), io.StringIO()
        with mock.patch.object(m.sys, "argv", ["x", str(d)]), contextlib.redirect_stdout(said):
            m.main()
        self.assertIn("line 12 115.20, deposits 96.00, balance due 19.20", said.getvalue())
        got = m.formfill.PdfReader(d / "940-2026.pdf").get_fields()
        self.assertEqual(got[f.AMOUNT_FIELDS["7"][0]]["/V"], "19,200")
        self.assertEqual(got[f.CHECKS["fringe"][0]]["/V"], "/1")
        self.assertIn("4              1,200.00   SlowBooks: exempt_payments, less line 5",
                      (d / "940-2026-worksheet.txt").read_text())

    def test_reading(self):
        class Books:
            base, served, asked = "http://x", None, []

            def get(self, path, **q):
                return {"/api/tax-forms/940": {"year": 2026}, "/health": {"version": "2.33.5"},
                        "/api/tax-forms/w2": {"w2": [{"employee": {"name": "Casey"}, "box5_medicare_wages": 9000.5}]},
                        "/api/tax-forms/liability": {"liabilities": [{"form": "941", "amount": 1},
                                                                     {"form": "940", "amount": q.get("quarter")}]}}[path]
        got = m.read(Books(), 2026)
        self.assertEqual(got["split"], {"taxable": D(7000), "over_base": D("2000.5")})
        self.assertEqual(got["quarters"], [1, 2, 3, 4])
        self.assertNotIn("Casey", json.dumps(got, default=str))

    def test_a_new_folder_starts_from_last_year(self):
        d = self.folder()
        new = d.parent / "940-2027"
        new.mkdir()
        self.assertIn("copied from 940-2026", m.start_inputs(new, 2027))
        got = load(new / "inputs.json")
        self.assertEqual((got["deposits"], got["exempt"], got["designee"]["pin"]), ("", [], ""))
        self.assertEqual(got["state_unemployment"]["states"], ["ID"])
        self.assertEqual(got["company"]["address2"], "Suite 4")

    def test_or_from_a_941(self):
        d = self.folder("941-2026-Q3")
        new = d.parent / "940-2026"
        new.mkdir()
        self.assertEqual(m.start_inputs(new, 2026), "company and signer copied from 941-2026-Q3")
        got = load(new / "inputs.json")
        self.assertEqual((got["company"]["zip"], got["signer"]["title"], got["deposits"], got["designee"]["name"]),
                         ("83800", "President", "", ""))

    def test_which_folder(self):
        self.assertEqual(m.folder_for("2026"), (m.FILINGS / "940-2026", 2026))
        for bad in ("26", "940"):
            with self.assertRaises(SystemExit):
                m.folder_for(bad)


if __name__ == "__main__":
    unittest.main()
