"""The published numbers come out again from the published futures, one line for
each. Run: python3 -m unittest discover -s demo/instant/tests"""
import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import summary  # noqa: E402

RESULTS = Path(__file__).resolve().parents[3] / "results"


class Published(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.published = json.loads((RESULTS / "instant.json").read_text())

    def futures(self, kind, run, start=""):
        """The files of one run, as the engine wrote them."""
        files = {}
        for line in gzip.decompress((RESULTS / f"instant-{kind}.jsonl.gz").read_bytes()).splitlines():
            row = json.loads(line)
            name = row.pop("from")
            if row.pop("run") == run and name.startswith(start):
                facts = row.pop("facts", None)
                files.setdefault(name, []).append({**row, "note": row["note"] + (f"\n{json.dumps(facts)}" if facts else "")})
        for name, rows in files.items():
            (self.folder / f"{name}.worlds").write_text("\n".join(map(json.dumps, rows)))
        return [self.folder / f"{name}.worlds" for name in sorted(files)]

    def same(self, found, published):
        """`found` is what was published. It goes through JSON first, which has no tuples."""
        published.pop("seconds") if "seconds" not in found else None      # of the whole run, from another file
        self.assertEqual(json.loads(json.dumps(found)), published)

    def test_when_step_30_is_decided(self):
        self.same(summary.points(self.futures("points", "53139325626")), self.published["step_30"])

    def test_when_the_planted_race_is_decided(self):
        for when in ("before", "after"):
            self.same(summary.points(self.futures("points", "53140732937", f"race-{when}")), self.published["planted_race"][when])

    def test_two_kills_at_every_pair_of_steps(self):
        self.same(summary.pairs(self.futures("pairs", "53151769953")), self.published["pairs"]["all"])


if __name__ == "__main__":
    unittest.main()
