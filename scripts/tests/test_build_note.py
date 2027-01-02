"""Tests scripts/build-note.py: a build whose id is not the one of its sources is refused."""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The name of the script has a hyphen, so `import` cannot load it.
SPEC = importlib.util.spec_from_file_location("build_note", ROOT / "scripts/build-note.py")
build = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build)


class OneId(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        for name in (*build.NAMED, "cluster/src/lib.rs"):
            (self.home / name).parent.mkdir(parents=True, exist_ok=True)
            (self.home / name).write_text(name)
        subprocess.run(["git", "init", "-q", self.home], check=True)
        subprocess.run(["git", "-C", self.home, "add", "cluster", "machine"], check=True)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.home)

    def refusal(self, said):
        """What the script says to a build that gives this id."""
        ran = {"reason": "build-script-executed", "env": [["VIRTAX_CLUSTER_BUILD", said]]}
        (self.home / "messages").write_text(json.dumps(ran))
        words = ["x", str(self.home), str(self.home / "messages"), "virtax", "ours"]
        with unittest.mock.patch("sys.argv", words), unittest.mock.patch.object(build, "note", return_value={}):
            try:
                build.main()
            except SystemExit as end:
                return str(end.code)
        return ""

    def test_the_id_of_the_sources_is_taken(self):
        self.assertEqual(self.refusal(build.counted_again(self.home)), "")

    def test_the_id_of_older_sources_is_refused(self):
        old = build.counted_again(self.home)
        (self.home / "cluster/src/lib.rs").write_text("changed")
        self.assertIn(f"the build says {old}", self.refusal(old))


if __name__ == "__main__":
    unittest.main()
