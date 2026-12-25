"""taxform's own Python -m unittest   (made-up figures only)"""
import copy
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal as D

import form8825 as m
import fill_8825 as f

EXAMPLE = pathlib.Path(__file__).parent / "examples" / "8825-2025"


def example():
    cfg = json.loads((EXAMPLE / "inputs.json").read_text())
    for letter, p in zip("ABCD", cfg["properties"]):
        p["letter"] = letter
    return cfg, f.book_rows(json.loads((EXAMPLE / "slowbooks.json").read_text()))


class Sums(unittest.TestCase):
    def test_example(self):
        cfg, rows = example()
        results, _, warn, _ = f.compute(rows, cfg)
        self.assertEqual([(W["2a"], W["18"], W["19"]) for W in results], [(18000, 9335, 8665), (42150, 29915, 12555)])
        self.assertTrue(any("Company Overhead" in w for w in warn))

    def test_every_dollar_is_placed_or_listed(self):
        cfg, rows = example()
        rows.append(("expenses", "Ask My Accountant", "Rentals", D("7.77")))
        _, detail, _, left = f.compute(rows, cfg)
        placed = sum(v if ln in ("2a", "2b") else -v for _, ln, a, v in detail if not a.startswith("(inputs"))
        self.assertEqual(placed + sum(left.values()), sum(f.net(s, v) for s, _, _, v in rows))

    def test_blank_means_not_given(self):
        cfg, rows = example()
        cfg["properties"][0].update(depreciation="", fair_rental_days=None, type="", lines=None)
        cfg.update(line21="", line22a=None, line22b=None, ignore_accounts=None)
        warn = f.compute(rows, cfg)[2]
        self.assertTrue(any("depreciation" in w and w.endswith("A") for w in warn))
        self.assertFalse(any("personal_use_days" in w for w in warn))

    def test_mistakes_in_the_inputs(self):
        cfg, rows = example()
        cfg["colour"], cfg["properties"][1]["depr"] = 1, 2
        cfg["properties"][1]["classes"].append("Rentals:300 Oak Avenue")
        warn = "\n".join(f.compute(rows, cfg)[2])
        self.assertIn("colour, depr (property 2)", warn)
        self.assertIn("'Rentals:300 Oak Avenue' has nothing", warn)
        for change in ({"lines": {"5a": 1}}, {"depreciation": "lots"}, {"classes": "Rentals"}):
            bad = copy.deepcopy(cfg)
            bad["properties"][0].update(change)
            with self.assertRaises(SystemExit):
                f.compute(rows, bad)

    def test_the_grid_as_rows(self):
        pl = {"classes": [{"class_name": "X"}, {"class_name": "Y"}],
              "accounts": {"income": [{"account_name": "Rent", "account_path": "Income: Rent", "amounts": [D("0.0"), D("5.10")]}],
                           "expenses": [{"account_name": "Water", "amounts": [D("2"), 0]}]}}
        self.assertEqual(f.book_rows({"amounts": f.amounts(pl)}),
                         [("income", "Income: Rent", "Y", D("5.10")), ("expenses", "Water", "X", D("2"))])


class Folders(unittest.TestCase):
    def test_which_folder(self):
        self.assertEqual(m.folder_for("2026"), (m.FILINGS / "8825-2026", 2026))
        self.assertEqual(m.folder_for("/x/8825-2026")[1], 2026)
        for bad in ("8825", "26", "/x/rentals"):
            with self.assertRaises(SystemExit):
                m.folder_for(bad)

    def test_first_inputs_then_the_next_year(self):
        _, rows = example()
        with tempfile.TemporaryDirectory() as t:
            first, second = pathlib.Path(t, "8825-2025"), pathlib.Path(t, "8825-2026")
            first.mkdir(), second.mkdir()
            m.start_inputs(first, 2025, rows)
            cfg = json.loads((first / "inputs.json").read_text())
            self.assertEqual([p["classes"] for p in cfg["properties"]], [["Rentals:12 Maple St"], ["Rentals:300 Oak Ave"]])
            cfg["properties"][0].update(address="12 Maple St", type=1, depreciation=4200, lines={"5": 1})
            (first / "inputs.json").write_text(json.dumps(cfg))
            self.assertIn("8825-2025", m.start_inputs(second, 2026, rows))
            p = json.loads((second / "inputs.json").read_text())["properties"][0]
            self.assertEqual((p["address"], p["type"], p["depreciation"], "lines" in p), ("12 Maple St", 1, "", False))

    def test_config_json_from_before(self):
        _, rows = example()
        with tempfile.TemporaryDirectory() as t:
            first, second = pathlib.Path(t, "8825-2025"), pathlib.Path(t, "8825-2026")
            first.mkdir(), second.mkdir()
            (first / "config.json").write_text((EXAMPLE / "inputs.json").read_text())
            self.assertIn("8825-2025", m.start_inputs(second, 2026, rows))
            m.rename_config(first)
            self.assertEqual([p.name for p in first.iterdir()], ["inputs.json"])
            (first / "config.json").write_text("{}")
            m.rename_config(first)  # both: neither is touched
            self.assertEqual((first / "config.json").read_text(), "{}")
            self.assertNotEqual((first / "inputs.json").read_text(), "{}")

    @unittest.skipUnless((m.ROOT / "forms" / "f8825.pdf").exists(), "needs forms/f8825.pdf")
    def test_the_whole_command(self):
        with tempfile.TemporaryDirectory() as t:
            folder = pathlib.Path(t, "8825-2025")
            shutil.copytree(EXAMPLE, folder)
            r = subprocess.run([sys.executable, m.__file__, str(folder)], capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stderr), (0, ""))
            self.assertTrue({"8825-2025.pdf", "8825-2025-worksheet.txt"} <= {p.name for p in folder.iterdir()})


if __name__ == "__main__":
    unittest.main()
