"""Tests of split.py with a small made-up trace. Its slices of 10 ms have the numbers
99 to 300, and the work of the future lies in the slices 100 to 119.
Run: python3 -m unittest discover -s demo/copy-speed/tests"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import split  # noqa: E402

TRACE = "\n".join(json.dumps({"type": "map", "data": data}) for data in (
    {"@exits": {"48,100": 5, "48,105": 7, "12,105": 1, "48,300": 90}},
    {"@exit_ns": {"48,100": 5000000, "48,105": 7000000, "12,105": 2000000, "48,300": 1}},
    {"@pages": {"write after read,101": 3, "read,99": 8}},
    {"@page_ns": {"write after read,101": 4000000, "read,99": 1}}))
FUTURE = {"kind": "future", "way": "copies", "run": "1", "began": 1000.5, "seconds": 0.75,
          "times": {"run": 0.1, "check": 0.1, "start the copy": 0.1, "clean up": 0.05}}


class Split(unittest.TestCase):
    def found(self, **other):
        with tempfile.TemporaryDirectory() as folder:
            trace, lines = Path(folder, "trace"), Path(folder, "lines")
            trace.write_text(TRACE)
            lines.write_text(json.dumps({**FUTURE, **other}) + "\n")
            return split.main(trace, "1000", lines, "copies", "1")

    def test_only_what_falls_into_the_work_is_counted(self):
        found = self.found()              # the work is from 1.0 to 1.2
        self.assertEqual((found["memory exits"], found["memory ms"]), (12, 12))
        self.assertEqual(found["asleep ms"], 2)
        self.assertEqual(found["in the machine ms"], 186)
        self.assertEqual(found["pages, write after read"], 3)
        self.assertNotIn("pages, read", found)

    def test_the_machine_that_was_saved_is_no_copy(self):
        with self.assertRaises(SystemExit):
            self.found(times={"run": 0.1, "check": 0.1, "clean up": 0.05})


if __name__ == "__main__":
    unittest.main()
