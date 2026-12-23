"""python -m unittest   (made-up figures only)"""
import json
import pathlib
import shutil
import tempfile
import unittest

import form941 as m

EX = pathlib.Path(__file__).parent / "examples"


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        for i, p in enumerate(sorted(EX.glob("*.json"))):
            shutil.copy(p, self.dir / f"{i}.json")  # names don't matter

    def put(self, name, data):
        (self.dir / name).write_text(json.dumps(data))

    def test_files_known_by_content(self):
        found, notes = m.read_folder(self.dir)
        self.assertEqual(set(found), set(m.NAMES))
        self.assertEqual(notes, [])

    def test_two_of_a_kind_stops(self):
        self.put("more.json", {"deposits": "1"})
        with self.assertRaisesRegex(SystemExit, "two inputs files"):
            m.read_folder(self.dir)

    def test_other_json_is_said_and_skipped(self):
        self.put("x.json", {"detail": "Not authenticated"})
        self.put("y.json", {"form": {}, "company": {}, "month_liability": []})
        self.assertEqual(len(m.read_folder(self.dir)[1]), 2)

    def test_broken_json_names_the_file(self):
        (self.dir / "bad.json").write_text('{"deposits": "1",}')
        with self.assertRaisesRegex(SystemExit, "bad.json"):
            m.read_folder(self.dir)

    def test_figures_are_required(self):
        with tempfile.TemporaryDirectory() as empty, self.assertRaisesRegex(SystemExit, "no 941 figures"):
            m.read_folder(pathlib.Path(empty))


if __name__ == "__main__":
    unittest.main()
