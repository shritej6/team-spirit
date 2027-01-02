"""Tests of compare.py with made-up lines of measurements.
Run: python3 -m unittest discover -s demo/copy-speed/tests"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compare  # noqa: E402


def whole(way, run, seconds, peak=0, at_once=4):
    """One measurement as record.py writes it. `peak` is the most memory used, in bytes."""
    level = {"before": 0, "peak": peak, "after": 0, "later": 0}
    return {"kind": "whole", "way": way, "how": "now", "at_once": at_once, "run": run, "futures": 1,
            "seconds": seconds, "processor_seconds": seconds, "verdicts": {"unknown": 0},
            "host": {what: level for what in ("memory", "shared", "disk", "pool")}}


class Compare(unittest.TestCase):
    def found(self, lines):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as file:
            file.write("".join(json.dumps(line) + "\n" for line in lines))
            file.flush()
            return compare.main(file.name)

    def test_before_and_after_are_compared_within_one_host(self):
        found = self.found([whole("plain", "1", 5), whole("copies", "1-before", 10, 1e6), whole("copies", "1-after", 8, 3e6),
                            whole("plain", "2", 9), whole("copies", "2-before", 20, 1e6), whole("copies", "2-after", 30, 1e6)])
        gain = found["after_against_before"]["now"][4]
        self.assertEqual(gain["time"]["each"], [0.8, 1.5])
        self.assertEqual(gain["more memory, MB"]["each"], [2, 0])
        self.assertEqual(found["seconds_by_host"]["now"]["best"]["1"],
                         {"plain": 5, "copies, before": 10, "copies, after": 8})

    def test_copies_of_an_unnamed_monitor_are_refused(self):
        with self.assertRaises(ValueError):
            self.found([whole("copies", "1", 5)])


if __name__ == "__main__":
    unittest.main()
