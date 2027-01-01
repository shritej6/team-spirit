"""The published numbers come from the raw lines: python3 -m unittest discover -s demo/busy/tests"""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
RESULTS = HERE.parents[1] / "results"
sys.path.insert(0, str(HERE))
import breakeven  # noqa: E402


class Published(unittest.TestCase):
    def setUp(self):
        self.said = json.loads((RESULTS / "busy.json").read_text())
        self.again = json.loads(json.dumps(breakeven.main(
            str(RESULTS / "busy.jsonl"), str(RESULTS / "busy-futures.jsonl.gz"))))

    def test_every_number_comes_out_again(self):
        self.assertEqual(self.again.keys(), self.said.keys())
        for name, value in self.again.items():
            self.assertEqual(value, self.said[name], name)

    def test_three_hosts_and_every_future_has_its_line(self):
        self.assertEqual(len(self.said["hosts"]), 3)
        self.assertEqual(self.said["verdicts_compared"],
                         sum(row["runs"] * row["futures"] for row in self.said["settings"]))


if __name__ == "__main__":
    unittest.main()
