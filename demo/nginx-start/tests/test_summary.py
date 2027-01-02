"""Tests of summary.py with made-up measurements.
Run: python3 -m unittest discover -s demo/nginx-start/tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import summary  # noqa: E402


def whole(way, at_once, run, seconds, before=100, peak=150):
    level = {"before": before, "peak": peak, "after": before, "later": before + 1}
    return {"kind": "whole", "way": way, "how": "now", "at_once": at_once, "run": run, "futures": 2,
            "seconds": seconds, "processor_seconds": seconds * 3,
            "host": {what: level for what in ("memory", "shared", "disk", "pool")},
            "verdicts": {"passed": 2, "failed": 0, "unknown": 0}}


def future(way, at_once, run, number, passed=True, **times):
    return {"kind": "future", "way": way, "how": "now", "at_once": at_once, "run": run, "number": number,
            "passed": passed, "tries": 1, "seconds": 9, "times": times}


class Summary(unittest.TestCase):
    def test_the_middle_run_counts_and_the_range_is_kept(self):
        (row,) = summary.settings([whole("plain", 4, run, seconds) for run, seconds in (("1", 5), ("2", 30), ("3", 6))], [])
        self.assertEqual(row["seconds"], {"median": 6, "least": 5, "most": 30})
        self.assertEqual(row["runs"], 3)

    def test_memory_and_disk_are_what_the_work_added(self):
        (row,) = summary.settings([whole("plain", 4, "1", 5)], [])
        self.assertEqual(row["memory"]["peak"]["median"], 50)
        self.assertEqual(row["memory"]["later"]["median"], 1)

    def test_the_best_setting_has_the_lowest_median(self):
        rows = summary.settings([whole("plain", 4, "1", 5), whole("plain", 8, "1", 4), whole("copies", 4, "1", 9)], [])
        best = summary.best(rows)
        self.assertEqual((best["now"]["plain"]["at_once"], best["now"]["copies"]["at_once"]), (8, 4))

    def test_ways_are_compared_on_the_same_runner(self):
        wholes = [whole("plain", 4, "1", 10), whole("copies", 4, "1", 5), whole("plain", 4, "2", 30), whole("copies", 4, "2", 10)]
        found = summary.ratios(wholes, summary.best(summary.settings(wholes, [])))
        self.assertEqual(found["now"]["seconds"], {"median": 2.5, "least": 2, "most": 3})

    def test_runs_before_virtax_was_installed_stay_apart(self):
        rows = summary.settings([whole("plain", 4, "1-bare", 1), whole("plain", 4, "1", 5)], [])
        self.assertEqual(sorted(row["way"] for row in rows), ["plain", "plain, no Virtax on the host"])

    def test_parts_are_medians_over_futures(self):
        (row,) = summary.settings([whole("plain", 4, "1", 5)],
                                  [future("plain", 4, "1", n, check=seconds) for n, seconds in enumerate((1, 2, 9))])
        self.assertEqual(row["parts"], {"check": 2})
        self.assertEqual(row["run_again"], 0)


if __name__ == "__main__":
    unittest.main()
