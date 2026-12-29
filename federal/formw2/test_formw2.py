"""taxform's own Python -m unittest   (made-up figures only)

The SSNs are two that SSA cancelled long ago because they were printed in advertisements.
"""
import contextlib
import copy
import io
import json
import pathlib
import tempfile
import types
import unittest
from unittest import mock
from decimal import Decimal

import formw2 as m  # first: it sets the path the others are found on
import copies_w2
import efw2
import figures_w2 as fig
import w2_idaho
from filing import load

HERE = pathlib.Path(__file__).parent
EXAMPLE = HERE / "examples" / "w2-2026"
SSNS = {"1": "078051120", "2": "219099999"}
FORM = m.ROOT / "forms" / "fw2--2026.pdf"


def at(record, first, last):
    """By the spec's positions, which count from 1."""
    return record[first - 1:last]


class Case(unittest.TestCase):
    def setUp(self):
        self.data, self.inp = load(EXAMPLE / "slowbooks.json"), load(EXAMPLE / "inputs.json")

    def figures(self):
        return fig.figures(copy.deepcopy(self.data), self.inp, m.STATES)

    def records(self, state=w2_idaho):
        c, people, problems, _ = self.figures()
        self.assertEqual(problems, [])
        return efw2.build(2026, c, people, SSNS, state)

    def boxes(self, i, **boxes):
        self.inp["employees"][str(i)]["boxes"] = boxes


class WageFile(Case):
    def test_order_and_length(self):
        r = self.records()
        self.assertEqual([x[:2] for x in r], ["RA", "RE", "RW", "RS", "RW", "RO", "RS", "RT", "RU", "RV", "RF"])
        self.assertEqual({len(x) for x in r}, {512})
        self.assertEqual([x[:2] for x in self.records(None)], ["RA", "RE", "RW", "RW", "RO", "RT", "RU", "RF"])

    def test_no_optional_records_without_their_boxes(self):
        self.boxes(2)
        self.assertEqual([x[:2] for x in self.records(None)], ["RA", "RE", "RW", "RW", "RT", "RF"])

    def test_submitter_and_employer(self):
        ra, re_ = self.records()[:2]
        for first, last, want in ((3, 11, "123456789"), (12, 19, "MADEUP01"), (20, 28, " " * 9), (29, 29, "0"),
                                  (30, 35, " " * 6), (36, 37, "98"), (38, 94, "MAPLE STREET RENTALS INC"),
                                  (95, 116, ""), (117, 138, "12 MAPLE ST"), (139, 160, "SPRINGFIELD"), (161, 162, "ID"),
                                  (163, 167, "83800"), (168, 216, ""), (217, 273, "MAPLE STREET RENTALS INC"),
                                  (274, 295, ""), (296, 317, "12 MAPLE ST"), (318, 339, "SPRINGFIELD"), (340, 341, "ID"),
                                  (342, 346, "83800"), (347, 395, ""), (396, 422, "JORDAN OWNER"),
                                  (423, 437, "2085550100"), (438, 445, ""), (446, 485, "jordan@example.com"),
                                  (486, 499, ""), (500, 500, "L"), (501, 512, "")):
            self.assertEqual(at(ra, first, last), want.ljust(last - first + 1), (first, last))
        for first, last, want in ((3, 6, "2026"), (7, 7, ""), (8, 16, "123456789"), (17, 25, ""), (26, 26, "0"),
                                  (27, 39, ""), (40, 96, "MAPLE STREET RENTALS INC"), (97, 118, ""),
                                  (119, 140, "12 MAPLE ST"), (141, 162, "SPRINGFIELD"), (163, 164, "ID"),
                                  (165, 169, "83800"), (170, 173, ""), (174, 174, "N"), (175, 218, ""), (219, 219, "R"),
                                  (220, 220, ""), (221, 221, "0"), (222, 248, "JORDAN OWNER"), (249, 263, "2085550100"),
                                  (264, 278, ""), (279, 318, "jordan@example.com"), (319, 512, "")):
            self.assertEqual(at(re_, first, last), want.ljust(last - first + 1), (first, last))

    def test_employee(self):
        rw = self.records()[2]
        for first, last, want in ((3, 11, "078051120"), (12, 26, "JORDAN"), (27, 41, "Q"), (42, 61, "OWNER"),
                                  (62, 65, ""), (66, 87, ""), (88, 109, "12 MAPLE ST"), (110, 131, "SPRINGFIELD"),
                                  (132, 133, "ID"), (134, 138, "83800"), (139, 187, ""), (188, 198, "00004800000"),
                                  (199, 209, "00000431050"), (210, 220, "00005000000"), (221, 231, "00000310000"),
                                  (232, 242, "00005000000"), (243, 253, "00000072500"), (254, 264, "0" * 11),
                                  (265, 275, ""), (276, 286, "0" * 11), (287, 297, "00000200000"), (342, 352, ""),
                                  (397, 407, ""), (485, 485, ""), (486, 486, "0"), (487, 487, ""), (488, 488, "1"),
                                  (489, 489, "0"), (490, 512, "")):
            self.assertEqual(at(rw, first, last), want.ljust(last - first + 1), (first, last))

    def test_overtime_goes_on_the_optional_records(self):
        r = self.records()
        self.assertEqual(at(r[5], 243, 253), "00000015025")
        self.assertEqual((at(r[8], 3, 9), at(r[8], 325, 339)), ("0000001", "000000000015025"))

    def test_totals_and_end(self):
        rt, rf = self.records()[7], self.records()[-1]
        self.assertEqual((at(rt, 3, 9), at(rt, 10, 24), at(rt, 145, 159)),
                         ("0000002", "000000007145678", "000000000200000"))
        self.assertEqual(at(rf, 3, 16), "     000000002")

    def test_reads_back(self):
        data = efw2.text(self.records())
        back = efw2.read_back(data)
        self.assertEqual((back["1"], back["12TT"]), (Decimal("71456.78"), Decimal("150.25")))
        self.assertEqual(len(data), 11 * 514)
        for broken in (data[:-1], data.replace(b"RF", b"RT"), data.replace(b"00004800000", b"00004800001")):
            with self.assertRaises(ValueError):
                efw2.read_back(broken)

    def test_letters_the_file_takes(self):
        self.assertEqual(efw2.plain("José  O\u2019Brien-Núñez, Jr."), "JOSE O'BRIEN-NUNEZ JR")
        self.assertEqual(efw2.plain("12 1/2 Elm St., #4", "-'#/"), "12 1/2 ELM ST #4")

    def test_no_ssn_is_zeros(self):
        c, people, _, _ = self.figures()
        self.assertEqual(at(efw2.build(2026, c, people, {"1": "", "2": ""})[2], 3, 11), "0" * 9)


class Idaho(Case):
    def test_employee_record(self):
        rs = self.records()[3]
        for first, last, want in ((3, 4, "16"), (5, 9, ""), (10, 18, "078051120"), (19, 33, "JORDAN"), (34, 48, "Q"),
                                  (49, 68, "OWNER"), (69, 94, ""), (95, 116, "12 MAPLE ST"), (117, 138, "SPRINGFIELD"),
                                  (139, 140, "ID"), (141, 145, "83800"), (146, 149, ""), (150, 154, "00000"),
                                  (155, 202, ""), (203, 224, "0" * 22), (225, 247, ""),
                                  (248, 267, "00000000000000123456"), (268, 273, ""), (274, 275, "16"),
                                  (276, 286, "00004800000"), (287, 297, "00000171600"), (298, 308, ""),
                                  (309, 330, "0" * 22), (331, 512, "")):
            self.assertEqual(at(rs, first, last), want.ljust(last - first + 1), (first, last))

    def test_form_967(self):
        rv = self.records()[9]
        for first, last, want in ((3, 11, "123456789"), (12, 15, "MAPL"), (16, 24, "000123456"), (25, 25, "Q"),
                                  (26, 31, "122026"), (32, 42, "00007145700"), (43, 53, "00000237100"),
                                  (54, 64, "00000230000"), (65, 86, "0" * 22), (87, 97, "00000007100"), (98, 98, ""),
                                  (99, 120, "0" * 22), (121, 131, "00000007100"), (132, 132, ""), (133, 139, "0000002"),
                                  (140, 146, "0000000"), (147, 147, "0"), (148, 154, "0000002"), (155, 165, "0" * 11),
                                  (166, 176, "00000007100"), (177, 512, "")):
            self.assertEqual(at(rv, first, last), want.ljust(last - first + 1), (first, last))

    def test_refund_is_marked(self):
        self.inp["states"]["ID"]["payments"] = "2,400"
        rv = self.records()[9]
        self.assertEqual([at(rv, 87, 98), at(rv, 121, 132), at(rv, 166, 177)], ["00000002900-"] * 3)

    def test_guide_s_own_rounding(self):
        self.assertEqual([w2_idaho.whole(Decimal(x)) for x in ("7958.21", "149569.88", "0.50")], [7958, 149570, 1])

    def test_only_idaho_wages(self):
        self.data["w2"][1]["states"] = [
            {"state": "ID", "box16_state_wages": 20000, "box17_state_income_tax": 600},
            {"state": "WA", "box16_state_wages": 3456.78, "box17_state_income_tax": 0}]
        self.assertEqual(at(self.records()[9], 32, 42), "00006800000")
        self.assertFalse(any("WA" in n for n in self.figures()[3]))  # no income tax there
        self.data["w2"][1]["states"][1].update(state="OR", box17_state_income_tax=5)
        self.assertTrue(any("OR wages" in n for n in self.figures()[3]))
        self.data["w2"][1]["states"][1]["state"] = "WA"
        self.assertTrue(any("5.00 was withheld" in n for n in self.figures()[3]))

    def test_what_it_needs(self):
        self.inp["states"]["ID"] = {}
        self.assertEqual(sum("states ID" in p for p in self.figures()[2]), 3)
        self.inp["states"] = {}
        self.assertTrue(any("no ID group" in n for n in self.figures()[3]))


class States(Case):
    """Finding the modules in states/, and more than one of them at once."""

    def module(self, root, folder, change=()):
        text = (m.ROOT / "states" / "_template" / "w2_template.py").read_text()
        for a, b in change:
            self.assertIn(a, text)
            text = text.replace(a, b)
        path = root / folder / f"w2_made_up_{folder.strip('_')}.py"
        path.parent.mkdir(parents=True)
        path.write_text(text)

    def find(self, *modules):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(m.sys, "path", list(m.sys.path)):
            for x in modules:
                self.module(pathlib.Path(tmp), *x)
            return m.find_states(pathlib.Path(tmp))

    def test_ours(self):
        self.assertIn("ID", m.STATES)
        self.assertNotIn("XX", m.STATES)  # the template

    def test_a_new_folder_is_found(self):
        real = [('"XX", "Template", "00"', '"OR", "Oregon", "41"')]
        self.assertEqual(self.find(("a1", real), ("_a2",))["OR"].NAME, "Oregon")
        with self.assertRaisesRegex(SystemExit, "OR is already in"):
            self.find(("a3", real), ("a4", real))

    def test_an_unfinished_one_stops(self):
        with self.assertRaisesRegex(SystemExit, "not XX and 00"):
            self.find(("b1",))
        with self.assertRaisesRegex(SystemExit, "has no UPLOAD: see"):
            self.find(("b2", [("UPLOAD =", "UPLAOD =")]))

    def test_two_states_get_a_file_each(self):
        oregon = types.SimpleNamespace(**{k: getattr(w2_idaho, k) for k in m.PARTS})
        oregon.STATE, oregon.NAME, oregon.UPLOAD = "OR", "Oregon", "Oregon's site"
        oregon.employee = lambda c, e, ssn: efw2.Record("RS") if efw2.in_state(e, "OR") else None
        oregon.total = lambda c, people, year: None  # not every state has one
        self.inp["employees"]["2"]["work_state"] = "OR"
        self.inp["states"]["OR"] = dict(self.inp["states"]["ID"])
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(m.STATES, {"OR": oregon}), \
                mock.patch.object(m, "ask_ssns", return_value=SSNS) as asked:
            folder, said = pathlib.Path(tmp), io.StringIO()
            (folder / "w2-2026-efw2-sent.txt").write_text("mine")
            c, people, problems, _ = self.figures()
            self.assertEqual(problems, [])
            with contextlib.redirect_stdout(said):
                m.wage_file(folder, 2026, c, people)
            kinds = {p.name: [r[:2] for r in p.read_text().splitlines() if r[:2] in ("RS", "RV", "RW")]
                     for p in folder.glob("*.txt")}
            self.assertEqual((folder / "w2-2026-efw2-sent.txt").read_text(), "mine")
        self.assertEqual(kinds, {"w2-2026-efw2.txt": ["RW", "RW"], "w2-2026-efw2-ID.txt": ["RW", "RS", "RW", "RV"],
                                 "w2-2026-efw2-OR.txt": ["RW", "RW", "RS"], "w2-2026-efw2-sent.txt": []})
        self.assertEqual(asked.call_count, 1)
        self.assertIn("each state's own file to Idaho's TAP and Oregon's site", said.getvalue())
        self.assertIn("efw2-sent.txt is from before", said.getvalue())


class WorkState(Case):
    """Casey was paid in Idaho all year. Their work state was changed afterwards."""

    def setUp(self):
        super().setUp()
        self.data["w2"][1]["employee"]["work_state"] = "WA"

    def casey(self):
        _, people, problems, _ = self.figures()
        return [s["state"] for s in people[1]["states"]], "\n".join(problems)

    def test_the_paychecks_state_counts(self):
        self.data["paid_in"] = {"1": ["ID"], "2": ["ID"]}
        self.assertEqual(self.casey(), (["ID"], ""))
        self.data["w2"][1]["employee"]["work_state"], self.data["paid_in"]["2"] = "ID", ["WA"]  # the other way
        self.assertEqual(self.casey(), (["WA"], ""))

    def test_it_asks_when_it_cannot_tell(self):
        for known in (None, {"2": []}, {"2": ["ID", "WA"]}):
            self.data["paid_in"] = known
            self.assertIn("Casey Helper: which state were they paid in", self.casey()[1])
        self.data["w2"][1]["employee"]["work_state"], self.data["paid_in"] = "ID", {"2": []}
        self.assertIn("ID is their work state now", self.casey()[1])  # looked, and not found there
        self.data["w2"][1]["employee"]["work_state"] = None
        self.assertIn("they have no work state now", self.casey()[1])

    def test_the_answer(self):
        self.inp["employees"]["2"]["work_state"] = "id"
        self.assertEqual(self.casey(), (["ID"], ""))
        self.assertEqual(sum(r.startswith("RS") for r in self.records()), 2)
        self.inp["employees"]["2"]["work_state"] = "Idaho"
        self.assertIn("two letters", self.casey()[1])

    def test_no_state_wages_needs_no_answer(self):
        self.data["w2"][1].update(box16_state_wages=0, box17_state_income_tax=0)
        self.data["w3"].update(box16_state_wages=48000)
        self.assertEqual(self.casey(), ([], ""))

    def test_asking_slowbooks(self):
        asked = []

        class Books:
            def get(self, path, year, quarter, state):
                asked.append((path, state, quarter))
                return {"employees": [{"employee_id": 1}, {"employee_id": 2}] if (state, quarter) == ("ID", 2) else []}
        self.assertEqual(m.paid_in(Books(), 2026, self.data["w2"]), {"1": ["ID"], "2": ["ID"]})
        self.assertEqual(asked, [("/api/tax-forms/sui", s, q) for s in ("ID", "WA") for q in (1, 2, 3, 4)])


class Checks(Case):
    def problems(self):
        return "\n".join(self.figures()[2])

    def notes(self):
        return "\n".join(self.figures()[3])

    def test_example_is_clean(self):
        self.assertEqual(self.figures()[2], [])
        first, second = self.figures()[3]
        self.assertEqual(first, "Idaho Form 967: withheld 2371, paid 2300: 71 due")
        self.assertIn("no file with them has been through Idaho's TAP", second)

    def test_blank_inputs_say_what_is_needed(self):
        self.inp = {}
        for word in ("company name, address", "company ein", "bso_user_id", "contact name", "phone", "email"):
            self.assertIn(word, self.problems())

    def test_what_ssa_rejects(self):
        for boxes, want in (({"5": "100"}, "less than Social Security wages"), ({"3": "0"}, "box 4) with no wages"),
                            ({"3": "0", "4": "0", "5": "0"}, "box 6) with no wages"), ({"12TP": "5"}, "occupation code"),
                            ({"3": "184500.01", "5": "184500.01"}, "the most for 2026")):
            self.boxes(2, **boxes)
            self.assertIn(want, self.problems(), boxes)

    def test_totals_are_compared(self):
        self.data["w3"]["box1_federal_wages"] = 1
        self.assertIn("its W-3 says 1", self.problems())
        self.data["quarters"][0]["medicare_wages"] = 0
        self.assertIn("four 941s", self.notes())

    def test_taxes_are_compared_with_wages(self):
        self.boxes(1, **{"4": "3000"})
        self.assertIn("6.2% of box 3 is 3100.00", self.notes())

    def test_other_years_need_a_new_layout(self):
        self.data["year"] = 2027
        self.assertIn("SSA changes it every year", self.problems())

    def test_long_address_must_be_shortened(self):
        self.inp["employees"]["1"]["address"] = "12345 North Maple Street"
        self.assertIn("room for 22", self.problems())

    def test_entries_for_the_wrong_person_stop(self):
        self.inp["employees"]["1"]["who"] = "Casey Helper"
        with self.assertRaisesRegex(fig.InputError, "right person"):
            self.figures()

    def test_typos_are_said(self):
        self.boxes(1, **{"12ZZ": "5"})
        self.inp["contcat"] = {}
        self.assertIn("'12ZZ' under boxes", self.notes())
        self.assertIn("'contcat'", self.notes())

    def test_amounts(self):
        for bad in ("abc", "-1", "1.005", "NaN"):
            with self.assertRaises(fig.InputError):
                fig.money(bad, "x")
        self.assertEqual(fig.money("$1,234.5", "x"), Decimal("1234.50"))

    def test_emails_and_pins(self):
        for bad in ("a..b@x.com", "a@b@x.com", ".a@x.com", "a@x", "a@-x.com", "a @x.com", "a@x-.com"):
            self.inp["contact"]["email"] = bad
            self.assertIn("email", self.problems(), bad)
        # SSA's own examples
        self.assertEqual([fig.good_pin(p) for p in ("S-123456-6", "s-123456-6", "S 123456 6", "S-123456-4")],
                         [True, False, False, False])

    def test_ssns(self):
        for ssn, why in (("1", "9 digits"), ("666051120", "looks like"), ("912051120", "looks like"),
                         ("078001120", "looks like"), ("078051121", "last four"), ("078051120", None)):
            got = fig.bad_ssn(ssn, "1120", [])
            self.assertTrue(why in got if why else got is None, ssn)
        self.assertIn("someone else", fig.bad_ssn("078051120", "", ["078051120"]))


class Folder(Case):
    def test_starts_from_last_year(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = pathlib.Path(tmp) / "w2-2026", pathlib.Path(tmp) / "w2-2027"
            old.mkdir()
            new.mkdir()
            self.inp["employees"]["2"]["work_state"] = "ID"
            (old / "inputs.json").write_text(json.dumps(self.inp, default=str))
            self.assertIn("copied from w2-2026", m.start_inputs(new, 2027, self.data))
            got = load(new / "inputs.json")
            self.assertEqual(got["states"]["ID"], {"account": "000123456", "filing_cycle": "Q", "payments": ""})
            self.assertEqual(got["employees"]["2"]["boxes"], {})
            self.assertNotIn("work_state", got["employees"]["2"])  # asked again each year
            self.assertEqual(got["employees"]["1"]["middle"], "Q")

    def test_first_year_lists_the_employees_and_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            m.start_inputs(pathlib.Path(tmp), 2026, self.data)
            got = load(pathlib.Path(tmp) / "inputs.json")
        self.assertEqual([e["who"] for e in got["employees"].values()], ["Jordan Owner", "Casey Helper"])
        self.assertEqual(set(got["states"]["ID"]), {"account", "filing_cycle", "payments"})
        self.assertEqual(got["company"], fig.STARTER["company"])

    def test_first_year_has_slowbooks_company(self):
        self.data["company"] = {"name": "Maple", "address": None, "ein": "00-0000000"}
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("company", m.start_inputs(pathlib.Path(tmp), 2026, self.data))
            got = load(pathlib.Path(tmp) / "inputs.json")["company"]
        self.assertEqual(got, {**fig.STARTER["company"], "name": "Maple", "ein": "00-0000000"})


class Copies(Case):
    def test_more_than_fits_goes_on_another_form(self):
        self.boxes(1, **{"12W": "1", "12DD": "2", "12AA": "3", "12TT": "4"})
        c, people, _, _ = self.figures()
        first, second = copies_w2.sheets(c, people[0])
        self.assertEqual([first[i] for i in (20, 22, 24, 26)], ["D", "W", "AA", "DD"])
        self.assertEqual((second[20], second[21]), ("TT", "4.00"))
        self.assertNotIn(9, second)  # wages once only

    @unittest.skipUnless(FORM.exists(), "needs forms/fw2--2026.pdf")
    def test_three_copies_and_never_the_whole_ssn(self):
        c, people, _, _ = self.figures()
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "x.pdf"
            copies_w2.write(FORM, c, people[0], out)
            pages = [p.extract_text() for p in copies_w2.PdfReader(out).pages]
        self.assertEqual(copies_w2.form_year(FORM), 2026)
        self.assertEqual([sum("48,000.00" in p for p in pages), sum("XXX-XX-1120" in p for p in pages)], [3, 3])
        for name in ("Copy B", "Copy C", "Copy 2"):
            self.assertTrue(any(name in p and "48,000.00" in p for p in pages), name)

    @unittest.skipUnless(FORM.exists(), "needs forms/fw2--2026.pdf")
    def test_lower_half_is_white(self):
        import pypdfium2
        c, people, _, _ = self.figures()
        with tempfile.TemporaryDirectory() as tmp:
            for font in ("courier", "form"):
                out = pathlib.Path(tmp) / f"{font}.pdf"
                copies_w2.write(FORM, c, people[0], out, font)
                pdf = pypdfium2.PdfDocument(str(out))
                for page in pdf:
                    img = page.render(scale=1).to_pil().convert("L")
                    self.assertEqual(img.crop((0, 398, 612, 792)).getextrema(), (255, 255))
                    self.assertLess(img.crop((0, 0, 612, 396)).getextrema()[0], 100)
                pdf.close()

    def test_text_shrinks_only_when_it_has_to(self):
        fits = copies_w2.formfill.fitted
        self.assertEqual(fits("48,000.00", (0, 0, 119, 12)), 10)
        self.assertEqual(fits("Jr", (0, 0, 19, 12)), 10)
        self.assertEqual(fits("KOOTENAI COUNTY", (0, 0, 47, 12)), 5)  # never smaller
        self.assertLess(fits("a\nb\nc", (0, 0, 121, 36)), 10)  # three lines in box 14a


if __name__ == "__main__":
    unittest.main()
