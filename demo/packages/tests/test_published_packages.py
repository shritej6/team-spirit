"""The published numbers come out again from the published machines, one line for
each. Run: python3 -m unittest discover -s demo/packages/tests"""
import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import together  # noqa: E402

RESULTS = Path(__file__).resolve().parents[3] / "results"


class Published(unittest.TestCase):
    def test_the_updates_that_were_cut(self):
        published = json.loads((RESULTS / "packages.json").read_text())
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / "all-1.jsonl").write_bytes(gzip.decompress((RESULTS / "packages-machines.jsonl.gz").read_bytes()))
            for how, steps in published["steps"].items():       # which steps they were is in no published file
                for part, count in enumerate(steps["all"], 1):
                    (folder / f"{how}-{part}.steps").write_text(json.dumps({"all": ["a"] * count, "chosen": ["a"] * steps["held"]}))
            found = json.loads(json.dumps(together.summarize(folder, published["run"])))
        for part in published.keys() | found.keys():
            self.assertEqual(found.get(part), published.get(part), part)


if __name__ == "__main__":
    unittest.main()
