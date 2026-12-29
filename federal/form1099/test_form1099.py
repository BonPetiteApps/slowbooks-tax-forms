"""Made-up figures only. The two Social Security numbers are ones SSA cancelled long ago."""
import copy
import csv
import io
import json
import pathlib
import sys
import tempfile
import unittest
from decimal import Decimal as D

HERE = pathlib.Path(__file__).resolve().parent
sys.path[1:1] = [str(HERE), str(HERE.parents[1] / "common")]
import copies_1099 as paper  # noqa: E402
import figures_1099 as fig  # noqa: E402
import form1099 as m  # noqa: E402
import iris  # noqa: E402
import tax_ids  # noqa: E402
from filing import load  # noqa: E402

EXAMPLE = HERE / "examples" / "1099-2026"
FORMS = HERE.parents[1] / "forms"
HAVE_FORMS = all((FORMS / f).exists() for f in ("f1099nec.pdf", "f1099msc.pdf", "f1096.pdf"))


def template(form, change=lambda c: c, bom=False) -> bytes:
    out = io.StringIO(newline="")
    csv.writer(out, lineterminator="\r\n").writerow(change(list(iris.COLUMNS_2025[form])))
    return (b"\xef\xbb\xbf" if bom else b"") + out.getvalue().encode()


class Case(unittest.TestCase):
    def setUp(self):
        self.data, self.inp = load(EXAMPLE / "slowbooks.json"), load(EXAMPLE / "inputs.json")

    def vendor(self, key):
        return next(v for v in self.data["vendors"] if v["id"] == key)

    def mine(self, key, **what):
        self.inp["vendors"].setdefault(str(key), {}).update(what)

    def figures(self):
        return fig.figures(self.data, self.inp)

    def rows(self, form, **kw):
        payer, forms, problems, _, _ = self.figures()
        self.assertEqual(problems, [])
        files = iris.fill(template(form, **kw), 2026, payer, forms, form)
        return [list(csv.DictReader(io.StringIO(f.decode("utf-8-sig"), newline=""))) for f in files]


class Who(Case):
    def test_the_example(self):
        _, forms, problems, notes, left = self.figures()
        self.assertEqual([(f["form"], f["vendor"]["id"], f["box"]) for f in forms],
                         [("NEC", "3", {"1a": D("8450.25")}), ("NEC", "5", {"1a": D(3200)}),
                          ("MISC", "7", {"10": D(1500)}), ("MISC", "8", {"1": D(4800)})])
        self.assertEqual(problems, [])
        self.assertTrue(any("Casey Handy" in x and "900.00" in x for x in left))
        for words in ("Pipe Dreams Plumbing: paid 9,650.25 in all", "Big Box Hardware: paid 6,120.44",
                      "Robin Sample: no W-9", "first 'Robin', last 'Sample'"):
            self.assertTrue(any(words in n for n in notes), words)

    def test_each_box_has_its_own_minimum(self):
        for box, amount, wanted in (("MISC 1", 1999.99, False), ("MISC 1", 2000, True), ("MISC 2", 10, True),
                                    ("MISC 10", 599.99, False), ("MISC 10", 600, True), ("NEC 1a", 1999.99, False),
                                    ("NEC 1a", 2000, True)):
            self.vendor(8)["counts"] = self.vendor(8)["paid"] = amount
            self.mine(8, box=box)
            self.assertEqual(any(f["vendor"]["id"] == "8" for f in self.figures()[1]), wanted, (box, amount))

    def test_tax_withheld_needs_a_form_whatever_the_amount(self):
        self.mine(9, amounts={"NEC": {"1a": "900", "4": "216"}})
        self.assertIn("9", [f["vendor"]["id"] for f in self.figures()[1]])

    def test_misc_needs_a_box(self):
        self.mine(8, box="")
        self.assertTrue(any("Hilltop Storage" in p and "Which box" in p for p in self.figures()[2]))
        self.mine(8, box="MISC 99")
        self.assertRaises(fig.InputError, self.figures)

    def test_one_vendor_on_both_forms(self):
        self.mine(3, amounts={"NEC": {"1a": "6000"}, "MISC": {"1": "2450.25"}})
        _, forms, _, notes, _ = self.figures()
        self.assertEqual([f["form"] for f in forms if f["vendor"]["id"] == "3"], ["NEC", "MISC"])
        self.assertFalse(any("add to" in n for n in notes))
        self.mine(3, amounts={"NEC": {"1a": "6000"}})
        self.assertTrue(any("add to 6,000.00; SlowBooks counts 8,450.25" in n for n in self.figures()[3]))

    def test_a_vendor_slowbooks_doesnt_have(self):
        self.mine("x1", who="Old Book Roofing", name="Old Book Roofing LLC", tax_id="12-3456783", address="1 A St",
                  city="Springfield", state="ID", zip="83800", amounts={"NEC": {"1a": "5000"}})
        _, forms, problems, _, _ = self.figures()
        self.assertEqual(problems, [])
        self.assertIn("x1", [f["vendor"]["id"] for f in forms])

    def test_same_tax_id_twice(self):
        self.vendor(9)["tax_id"] = "219-09-9999"
        self.assertTrue(any("same tax ID" in p and "4,100.00" in p for p in self.figures()[2]))
        self.mine(9, skip=True)
        self.assertEqual(self.figures()[2], [])

    def test_two_small_ones_with_one_tax_id(self):
        self.vendor(5)["counts"] = self.vendor(5)["paid"] = 1200
        self.vendor(9)["tax_id"] = "219-09-9999"
        self.assertTrue(any("same tax ID" in p for p in self.figures()[2]))  # 2,100 together

    def test_what_stops_the_file(self):
        for change, words in ((dict(tax_id=""), "no tax ID"), (dict(tax_id="123456780"), "EIN or an SSN"),
                              (dict(tax_id="00-3456780"), "no EIN starts"), (dict(zip="838"), "ZIP"),
                              (dict(state="Idaho"), "two letters"), (dict(city=""), "no city"),
                              (dict(country="Canada"), "foreign"), (dict(address1="1 " + "Long " * 9), "35 characters"),
                              (dict(company="", name="Pipe", tax_id="219-09-9998"), "first and last")):
            self.setUp()
            self.vendor(3).update(change)
            self.assertTrue(any(words in p for p in self.figures()[2]), words)

    def test_old_slowbooks(self):
        for version, card, ahead in (("2.33.3", 1, 1), ("2.33.4", 0, 1), ("2.33.5", 0, 0), ("2.34.0", 0, 0), (None, 0, 0)):
            self.data["slowbooks_version"] = version
            notes = " ".join(self.figures()[3])
            self.assertEqual((notes.count("counts bills paid by credit card"), notes.count("ahead of their bills")),
                             (card, ahead), version)

    def test_paid_from(self):
        self.assertIn("From Checking 8,450.25, Visa 1,200.00.", " ".join(self.figures()[3]))
        rows = [{"kind": k, "paid_from": a, "amount": x, "is_voided": v} for k, a, x, v in (
            ("bill_payment", "Checking", "10.00", False), ("bank_entry", "Checking", "5.00", False),
            ("bill_payment", "Checking", "99.00", True), ("expense", "Checking", "7.00", False))]
        kept = m.by_account(rows)
        self.assertEqual(kept, {"Checking": D("15.00"), "Checking (Enter Expenses)": D("7.00")})
        self.data["vendors"][0]["paid_from"] = kept
        for version, said in (("2.33.5", True), ("2.33.6", False), ("2.34.0", False)):
            self.data["slowbooks_version"] = version
            self.assertEqual(any("counts Enter Expenses only from" in n for n in self.figures()[3]), said, version)
        storage = next(v for v in self.data["vendors"] if v["name"] == "Hilltop Storage")  # MISC: said even with no box or count
        storage.update(counts=0, paid_from={"Checking (Enter Expenses)": 4800})
        for box in ({}, {"8": {"box": "MISC 1"}}):
            self.inp["vendors"] = box
            self.assertTrue(any(n.startswith("Hilltop Storage: paid 4,800.00 in all") for n in self.figures()[3]))

    def test_wrong_vendor(self):
        self.mine(7, who="Somebody Else")
        self.assertRaises(fig.InputError, self.figures)

    def test_names(self):
        self.assertEqual(fig.split_name("Sample, Robin Q"), {"first": "Robin", "middle": "Q", "last": "Sample"})
        for name in ("Pipe Dreams LLC", "Sample & Sons", "Cher", "A B C D", "Sample Construction"):
            self.assertIsNone(fig.split_name(name), name)

    def test_tax_ids(self):
        self.assertEqual([tax_ids.kind(x) for x in ("12-3456789", "219-09-9999", "912-70-0000", "123456789")],
                         ["EIN", "SSN", "ITIN", ""])
        self.assertEqual((tax_ids.masked("12-3456789", "EIN"), tax_ids.masked("219099999", "SSN")),
                         ("XX-XXX6789", "XXX-XX-9999"))


class Iris(Case):
    def test_values_under_their_headers(self):
        (plumber, person), = self.rows("NEC")
        self.assertEqual(plumber["Box 1 - Nonemployee compensation"], "8450.25")
        self.assertEqual((plumber["Recipient TIN Type"], plumber["Recipient Taxpayer ID Number"]), ("EIN", "12-3456780"))
        self.assertEqual((plumber["Recipient Address Line 1"], plumber["Recipient Address Line 2"]),
                         ("40 Oak Ave", "Suite 2"))  # IRIS takes no periods or number signs in an address
        self.assertEqual((person["Recipient Name Type"], person["Recipient First Name"], person["Recipient City/Town"],
                          person["Recipient ZIP/Postal Code"]), ("I", "Robin", "St Maries", "838001234"))
        self.assertEqual((person["2nd TIN Notice"], person["Tax Year"], person[iris.CFSF]), ("N", "2026", "ID"))
        self.assertEqual(person["Box 4 - Federal income tax withheld"], "")  # 0.00 gets a file rejected

    def test_misc(self):
        (lawyer, storage), = self.rows("MISC")
        self.assertEqual(lawyer["Box 10 - Gross proceeds paid to an attorney"], "1500.00")
        self.assertEqual(lawyer["Recipient Business or Entity Name Line 1"], "Example & Counsel PLLC")
        self.assertEqual((storage["Box 1 - Rents"], storage["FATCA Filing Requirements"]), ("4800.00", "N"))

    def test_columns_moved_renamed_and_added(self):
        def newer(cols):
            cols = ["Box 1a - Nonemployee compensation*" if c.startswith("Box 1 ") else c for c in cols]
            return [*reversed(cols), "Box 1b - Cash tips"]
        (plumber, _), = self.rows("NEC", change=newer, bom=True)
        self.assertEqual(plumber["Box 1a - Nonemployee compensation*"], "8450.25")
        self.assertEqual(plumber["Payer Taxpayer ID Number"], "12-3456789")
        self.assertEqual(iris.unfilled(template("NEC", newer), "NEC"), ["Box 1b - Cash tips"])

    def test_a_template_that_doesnt_fit_writes_nothing(self):
        payer, forms, _, _, _ = self.figures()
        for change in (lambda c: [x for x in c if not x.startswith("Box 1 ")],
                       lambda c: ["Box 1 - Something else" if x.startswith("Box 1 ") else x for x in c],
                       lambda c: [*c, "Payer Phone"], lambda c: [*c, "Office Code*"][0:len(c) + 1], lambda c: ["Name"]):
            with self.assertRaises(SystemExit):
                iris.fill(template("NEC", change), 2026, payer, forms, "NEC")
        with self.assertRaises(SystemExit):  # the other form's template
            iris.fill(template("NEC"), 2026, payer, forms, "MISC")

    def test_a_hundred_to_a_file(self):
        for i in range(120):
            self.data["vendors"].append({**copy.deepcopy(self.vendor(3)), "id": 100 + i, "tax_id": f"12-4{i:06}"})
        self.assertEqual([len(f) for f in self.rows("NEC")], [100, 22])

    def test_long_name_takes_two_lines(self):
        self.vendor(3)["company"] = "The Greater Springfield Plumbing and Heating Company LLC"
        (plumber, _), = self.rows("NEC")
        self.assertEqual((plumber["Recipient Business or Entity Name Line 1"],
                          plumber["Recipient Business or Entity Name Line 2"]),
                         ("The Greater Springfield Plumbing and", "Heating Company LLC"))

    def test_no_tax_id(self):
        self.mine(3, tax_id="none")
        (plumber, _), = self.rows("NEC")
        self.assertEqual((plumber["Recipient TIN Type"], plumber["Recipient Taxpayer ID Number"]), ("", ""))

    def test_state(self):
        self.mine(3, state_tax={"state": "ID", "withheld": "100", "income": "8450.25"})
        self.assertTrue(any("state_accounts" in p for p in self.figures()[2]))
        self.inp["state_accounts"] = {"ID": "000123456"}
        (plumber, _), = self.rows("NEC")
        self.assertEqual([plumber["State 1" + s] for s in iris.STATE[:4]], ["ID", "100.00", "000123456", "8450.25"])


@unittest.skipUnless(HAVE_FORMS, "needs f1099nec.pdf, f1099msc.pdf and f1096.pdf in forms/")
class Paper(Case):
    def text(self, make):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "x.pdf"
            make(out)
            return [p.extract_text() for p in paper.PdfReader(out).pages]

    def test_recipient_copy(self):
        payer, forms, _, _, _ = self.figures()
        pages = self.text(lambda out: paper.recipient(FORMS / "f1099nec.pdf", 2026, payer, forms[1], out))
        self.assertEqual(len(pages), 2)
        for words in ("Copy B", "3,200.00", "XXX-XX-9999", "Robin Sample", "Maple Street Rentals Inc", "2026"):
            self.assertIn(words, pages[0])
        self.assertIn("Instructions for Recipient", pages[1])
        self.assertNotIn("219-09", "".join(pages))
        forms[1]["state"] = {"state": "ID", "withheld": D(5), "income": D(0), "account": "1"}
        self.assertEqual(len(self.text(lambda out: paper.recipient(FORMS / "f1099nec.pdf", 2026, payer, forms[1], out))), 3)

    def test_every_box_lands_on_its_own_box(self):
        """Fill each amount by our number, and find it in the form's box with that name."""
        for kind, file in paper.FILES.items():
            text, _ = paper.places(FORMS / file)
            at = [tuple(text[n][0]) for n in paper.RIGHT[kind].values()] + [tuple(text[n][0]) for n in paper.LEFT.values()]
            self.assertEqual(len(at), len(set(at)))

    def test_preprinted_is_text_only_two_to_a_page(self):
        payer, forms, _, _, _ = self.figures()
        nec = [f for f in forms if f["form"] == "NEC"] * 2
        pages = self.text(lambda out: paper.preprinted(FORMS / "f1099nec.pdf", 2026, payer, nec[:3], out))
        self.assertEqual([p.count("Maple Street Rentals Inc") for p in pages], [2, 1])
        self.assertIn("219-09-9999", pages[0])  # the IRS's copy has the whole number
        self.assertIn("8450.25", pages[0])
        self.assertNotIn("Nonemployee", pages[0])

    def test_1096(self):
        payer, forms, _, _, _ = self.figures()
        for kind, file, amount in (("NEC", "f1096.pdf", "11650.25"), ("MISC", "f1096.pdf", "6300.00")):
            page, = self.text(lambda out: paper.transmittal(FORMS / file, payer, forms, kind, out))
            self.assertIn(amount, page)
            self.assertIn("\nX", page)

    def test_revision(self):
        self.assertTrue(paper.right_revision(FORMS / "f1099nec.pdf", "NEC"))
        self.assertFalse(paper.right_revision(FORMS / "f1099nec.pdf", "MISC"))


class Command(Case):
    def test_read_keeps_only_what_it_needs(self):
        class Books:
            base, served, asked = "http://localhost:1", None, ["/api/vendors", "/api/vendors/2/payment-history?x"]

            def get(self, path, **q):
                if "summary" in path:
                    return {"items": [{"vendor_id": 1, "total_paid": D(2500), "vendor_1099_type": "NEC", "w9_on_file": True}]}
                if "history" in path:
                    return {"total": {"1": "2600.00", "2": "9000.00", "3": "50.00"}[path.split("/")[3]], "rows": []}
                if path == "/health":
                    return {"version": "9"}
                return [{"id": i, "name": f"V{i}", "tax_id": "12-3456780", "email": "x@example.com"} for i in (1, 2, 3)]
        got = m.read(Books(), 2026)
        self.assertEqual([v["id"] for v in got["vendors"]], [1, 2])
        self.assertEqual((got["vendors"][0]["counts"], got["vendors"][0]["paid"]), (D(2500), D(2600)))
        self.assertNotIn("email", got["vendors"][0])
        self.assertNotIn("tax_id", got["vendors"][1])

    def test_inputs_start_from_last_year_or_the_w2s(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            for f in ("w2-2026", "1099-2026", "1099-2027"):
                (tmp / f).mkdir()
            (tmp / "w2-2026" / "inputs.json").write_text(json.dumps({"company": {"name": "From W-2s"}}))
            self.assertIn("w2-2026", m.start_inputs(tmp / "1099-2026", 2026, self.data))
            got = load(tmp / "1099-2026" / "inputs.json")
            self.assertEqual((got["company"]["name"], set(got["vendors"])), ("From W-2s", {"7", "8"}))
            self.assertEqual(got["vendors"]["8"]["box"], "")
            self.vendor(8)["misc_box"] = "1"  # SlowBooks 2.34.0 on
            m.start_inputs(tmp / "1099-2026", 2026, self.data)
            self.assertEqual(load(tmp / "1099-2026" / "inputs.json")["vendors"]["8"]["box"], "MISC 1")
            self.mine(7, state_tax={"state": "ID"})
            (tmp / "1099-2026" / "inputs.json").write_text(json.dumps(self.inp, default=str))
            m.start_inputs(tmp / "1099-2027", 2027, self.data)
            got = load(tmp / "1099-2027" / "inputs.json")
            self.assertEqual(got["vendors"]["7"], {"who": "Example & Counsel PLLC", "box": "MISC 10"})

    def test_due_dates(self):
        self.assertEqual([m.due(2027, *d) for d in ((1, 31), (2, 15), (2, 28), (3, 31))],
                         ["February 1, 2027", "February 16, 2027", "March 1, 2027", "March 31, 2027"])


if __name__ == "__main__":
    unittest.main()
