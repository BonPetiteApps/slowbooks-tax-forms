"""taxform's own Python -m unittest"""
import pathlib
import re
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = {"941": "form941", "940": "form940", "w2": "formw2", "1099": "form1099", "8825": "form8825"}


class Options(unittest.TestCase):
    def test_options_md_has_every_option_under_its_form(self):
        have = {}
        for form, name in SCRIPTS.items():
            said = subprocess.run([sys.executable, ROOT / "federal" / name / f"{name}.py", "--help"],
                                  capture_output=True, text=True, check=True).stdout
            have[form] = set(re.findall(r"^  (?:-h, )?(--[a-z-]+)", said, re.M))
        told, forms = {f: set() for f in SCRIPTS}, []
        for line in (ROOT / "OPTIONS.md").read_text().splitlines():
            if line.startswith("## "):
                forms = [*SCRIPTS] if line == "## Every form" else []
            cells = [c.strip() for c in line.split("|")]
            if line.startswith("| `--") and len(cells) in (4, 5):
                option = re.match(r"`(--[a-z-]+)", cells[1])[1]
                for f in forms or cells[2].split(", "):
                    told[f].add(option)
        self.assertEqual(told, have)


if __name__ == "__main__":
    unittest.main()
