"""Plants faults in a copy of a real package. The tests here and in release/tests use it."""
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "results/evidence"
RUNS = ROOT / "results/app"


class Planted(unittest.TestCase):
    """`self.folder` is a copy of the fixed shield's package, and `self.id` its real id."""

    kind = "upgrade-now"

    def setUp(self):
        self.space = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.space)
        self.fresh()
        self.id = hashlib.sha256((self.folder / "manifest.json").read_bytes()).hexdigest()

    def fresh(self):
        """Puts an unchanged copy of the package in place."""
        self.folder = self.space / "package"
        shutil.rmtree(self.folder, ignore_errors=True)
        shutil.copytree(PACKAGES / self.kind, self.folder)

    def lines(self):
        return (self.folder / "records.jsonl").read_text().splitlines()

    def put(self, lines, hide=False):
        """Writes other records. With `hide`, the manifest is made to fit them."""
        data = "".join(line + "\n" for line in lines).encode()
        (self.folder / "records.jsonl").write_bytes(data)
        if hide:
            self.manifest(lambda manifest: manifest["files"].update({"records.jsonl": {
                "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}}))

    def manifest(self, change):
        """Writes the manifest again after `change` worked on it."""
        path = self.folder / "manifest.json"
        manifest = json.loads(path.read_text())
        change(manifest)
        path.write_text(json.dumps(manifest))


def changed(line, **fields):
    """The same record with other values in these fields."""
    return json.dumps(json.loads(line) | fields)
