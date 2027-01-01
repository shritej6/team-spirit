"""The published numbers come from the raw lines: python3 -m unittest discover -s demo/busy/tests"""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
RESULTS = HERE.parents[1] / "results"
sys.path.insert(0, str(HERE))
import breakeven  # noqa: E402
import closer  # noqa: E402


def saved(name):
    return json.loads((RESULTS / f"{name}.json").read_text())


class Published(unittest.TestCase):
    def test_every_number_comes_out_of_the_raw_lines_again(self):
        for name in ("busy", "busy-closer"):
            again = json.loads(json.dumps(breakeven.main(
                str(RESULTS / f"{name}.jsonl"), str(RESULTS / f"{name}-futures.jsonl.gz"))))
            for part, value in saved(name).items():
                self.assertEqual(again[part], value, (name, part))
            self.assertEqual(again.keys(), saved(name).keys())

    def test_three_hosts_and_every_future_has_its_line(self):
        for name in ("busy", "busy-closer"):
            said = saved(name)
            self.assertEqual(len(said["hosts"]), 3)
            self.assertEqual(said["verdicts_compared"], sum(row["runs"] * row["futures"] for row in said["settings"]))

    def test_the_second_model_comes_out_again(self):
        again = closer.main(RESULTS / "busy.json", RESULTS / "busy-closer.json")
        self.assertEqual(json.loads(json.dumps(again)), saved("busy-model"))


if __name__ == "__main__":
    unittest.main()
