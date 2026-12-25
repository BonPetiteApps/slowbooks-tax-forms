"""taxform's own Python -m unittest"""
import pathlib
import tempfile
import unittest
from decimal import Decimal

from filing import load


class Load(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as t:
            path = pathlib.Path(t, "inputs.json")
            path.write_text(text)
            return load(path)

    def test_a_comma_after_the_last_entry(self):
        self.assertEqual(self.read('{"a": {"b": 1.10,\n  },\n "c": ["x", "y" , ],\n}\n'),
                         {"a": {"b": Decimal("1.10")}, "c": ["x", "y"]})

    def test_text_is_left_alone(self):
        self.assertEqual(self.read(r'{"a": "one, }", "b": "quote \", ] and \\", "c": ",]"}'),
                         {"a": "one, }", "b": 'quote ", ] and \\', "c": ",]"})

    def test_other_mistakes_stop(self):
        for text, why in (('{"a": 1,, }', "can't read"), ('{"a": 1\n"b": 2}', "line 2"), ("[1]", "one group"),
                          ('{"x": {"12TT": "1", "12TT": "2"}}', '"12TT" is there twice')):
            with self.assertRaisesRegex(SystemExit, why):
                self.read(text)


if __name__ == "__main__":
    unittest.main()
