"""The published numbers come out again from the published machines, one line for
each. Run: python3 -m unittest discover -s demo/power/tests"""
import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slept  # noqa: E402
import summary  # noqa: E402

RESULTS = Path(__file__).resolve().parents[3] / "results"


class Published(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def again(self, program, name, machines):
        """(what `program` says of the published machines, what was published)"""
        (self.folder / f"{'sleep' if program is slept else 'all'}-1.jsonl").write_bytes(gzip.decompress((RESULTS / machines).read_bytes()))
        published = json.loads((RESULTS / f"{name}.json").read_text())
        for how, count in published.get("steps", {"now": 52}).items():
            (self.folder / f"{how}.steps").write_text(json.dumps(["a step"] * count))
        return json.loads(json.dumps(program.summarize(self.folder, published["run"]))), published

    def test_the_power_cuts(self):
        found, published = self.again(summary, "power", "power-machines.jsonl.gz")
        # Published before there was this check, and before the shield was mended (docs/POWER.md).
        self.assertIs(found["checks"].pop("undo_works"), False)
        self.assertEqual({**found, "ok": True}, published)
        self.assertTrue(all(found["checks"].values()), found["checks"])

    def test_the_machines_that_slept(self):
        found, published = self.again(slept, "power-sleep", "power-sleep-machines.jsonl.gz")
        for said in (found, published):      # they came in another order from the runners
            said["not_passed"].sort(key=json.dumps)
        self.assertEqual(found, published)


if __name__ == "__main__":
    unittest.main()
