"""The published verdicts come out again from the published futures, one line for
each. Run: python3 -m unittest discover -s demo/live/tests"""
import gzip
import json
import sys
import unittest
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rules  # noqa: E402

RESULTS = Path(__file__).resolve().parents[3] / "results"


class Published(unittest.TestCase):
    def test_what_the_copies_of_each_server_said(self):
        futures = defaultdict(list)
        for line in gzip.decompress((RESULTS / "live.jsonl.gz").read_bytes()).splitlines():
            one = json.loads(line)
            futures[one["state"], one["how"], one["planted"], one["way"]].append(json.dumps(one["record"]))
        judged = 0
        for report in json.loads((RESULTS / "live.json").read_text()):
            for way in ("live", "fresh"):
                said = (report.get(way) or {}).get("test")
                if said:
                    found = rules.read(futures[report["state"], report["how"], report["planted"], way])
                    counted = {"steps": ["a step"] * said["steps"], **said["counted"]}      # their names are not published
                    again = rules.kill_test(found, counted, {"ok": True, "U": "0"}, report[way]["look"])
                    self.assertEqual(json.loads(json.dumps(again)), {name: said[name] for name in again}, (report["state"], way))
                    judged += 1
        self.assertEqual(judged, len(futures))


if __name__ == "__main__":
    unittest.main()
