"""In this folder:  ../../.venv/bin/python -m unittest   (made-up figures only)

The positions come from SSA's Publication 42-007. Change them to what your state's guide
says, not to what the script made.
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

import w2_template as state  # noqa: E402  YOUR STATE: your module's name

SETTINGS = {"account": "12-3456789"}  # YOUR STATE: a made-up value for each of NEEDS
ACCOUNT = "123456789"  # and the account as it should be in the file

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

    def test_total_record(self):  # YOUR STATE: all of it, or that there is none
        rv = next(r for r in self.records() if r.startswith("RV"))
        self.check(rv, ((3, 4, state.CODE), (5, 11, "0000002"), (12, 26, "000000007145678"),
                        (27, 41, "000000000237140"), (42, 512, "")))

    def test_missing_settings_are_said(self):
        self.inp["states"][state.STATE] = {}
        self.assertEqual(sum(f"states {state.STATE}" in p for p in self.figures()[2]), len(state.NEEDS))

    def test_no_wages_there_no_records(self):
        for e in self.inp["employees"].values():
            e["work_state"] = "WA"
        self.assertEqual([r for r in self.records() if r[:2] in ("RS", "RV")], [])


if __name__ == "__main__":
    unittest.main()
