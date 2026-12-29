"""In this folder:  ../../.venv/bin/python -m unittest   (made-up figures only)

RS positions are SSA's Publication 42-007, which Illinois' IDR-986 (R-10/26) points to.
RV positions are from page 3 of IDR-986.
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[1:1] = [str(ROOT / "federal" / "formw2"), str(pathlib.Path(__file__).parent)]
import formw2  # noqa: E402  first: it sets the path the others are found on
import efw2  # noqa: E402
import figures_w2 as fig  # noqa: E402
from filing import load  # noqa: E402

import w2_illinois as state  # noqa: E402

SETTINGS = {"account": "12-3456789 000"}
ACCOUNT = "123456789000"

EXAMPLE = ROOT / "federal" / "formw2" / "examples" / "w2-2026"
SSNS = {"1": "078051120", "2": "219099999"}  # cancelled long ago, after advertisements printed them


class State(unittest.TestCase):
    """The W-2 example, with both employees paid in this state."""

    def setUp(self):
        self.data, self.inp = load(EXAMPLE / "slowbooks.json"), load(EXAMPLE / "inputs.json")
        self.inp["states"] = {state.STATE: dict(SETTINGS)}
        for e in self.inp["employees"].values():
            e["work_state"] = state.STATE

    def figures(self):
        return fig.figures(self.data, self.inp, {**formw2.STATES, state.STATE: state})

    def records(self):
        c, people, problems, _ = self.figures()
        self.assertEqual(problems, [])
        out = efw2.build(2026, c, people, SSNS, state)
        efw2.read_back(efw2.text(out))
        return out

    def check(self, record, positions):
        for first, last, want in positions:
            self.assertEqual(record[first - 1:last], want.ljust(last - first + 1), (first, last))

    def test_employee_record(self):
        rs = next(r for r in self.records() if r.startswith("RS"))
        self.check(rs, (
            (3, 4, state.CODE), (5, 9, ""), (10, 18, "078051120"), (19, 33, "JORDAN"), (34, 48, "Q"),
            (49, 68, "OWNER"), (69, 72, ""), (73, 94, ""), (95, 116, "12 MAPLE ST"), (117, 138, "SPRINGFIELD"),
            (139, 140, "ID"),  # where they live, not the state they were paid in
            (141, 145, "83800"), (146, 202, ""), (203, 224, "0" * 22), (225, 247, ""),
            (248, 267, ACCOUNT), (268, 273, ""), (274, 275, state.CODE),
            (276, 286, "00004800000"),  # $48,000.00
            (287, 297, "00000171600"),  # $1,716.00
            (298, 308, ""), (309, 330, "0" * 22), (331, 512, "")))

    def test_total_record(self):
        rv = next(r for r in self.records() if r.startswith("RV"))
        self.check(rv, ((3, 9, "0000002"), (10, 24, "000000007145678"), (25, 39, "000000000237140"), (40, 512, "")))

    def test_account(self):
        for account, bad in (("12-3456789", 0), ("12-3456789 000", 0), ("1234-5678", 1), ("", 1)):
            self.assertEqual(len(state.problems({"account": account})), bad, account)
        self.inp["states"]["IL"]["account"] = "98-7654321"
        self.assertTrue(any("doesn't start with the company's EIN" in n for n in self.figures()[3]))

    def test_missing_settings_are_said(self):
        self.inp["states"][state.STATE] = {}
        self.assertEqual(sum(f"states {state.STATE}" in p for p in self.figures()[2]), len(state.NEEDS))

    def test_no_wages_there_no_records(self):
        for e in self.inp["employees"].values():
            e["work_state"] = "WA"
        self.assertEqual([r for r in self.records() if r[:2] in ("RS", "RV")], [])


if __name__ == "__main__":
    unittest.main()
