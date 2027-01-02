"""Each future of the killed upgrade runs apart from the computer that checks it, and from the others.

The real program needs root on Linux. This test puts a false `unshare` in its place, which only
says what the future would share with the computer.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Ends where the future would begin, and says what that future shares with the computer.
UNSHARE = f"""#!{sys.executable}
import argparse, json
own = argparse.ArgumentParser(allow_abbrev=False)
for short, name in (("-m", "--mount"), ("-p", "--pid"), ("-n", "--net"), ("-f", "--fork")):
    own.add_argument(short, name, action="store_true")
own.add_argument("--mount-proc", action="store_true")
own.add_argument("--kill-child", action="store_true")
own.add_argument("command", nargs=argparse.REMAINDER)
said = vars(own.parse_args())
print(json.dumps({{"shared": [name for name in ("mount", "pid", "net") if not said[name]], "command": said["command"]}}))
"""
AS_ROOT = "import os, sys; os.geteuid = lambda: 0; from checker import upgrade; upgrade.main(sys.argv[1:])"


class Apart(unittest.TestCase):
    def test_a_future_shares_no_files_no_processes_and_no_network(self):
        with tempfile.TemporaryDirectory() as folder:
            tool = Path(folder) / "unshare"
            tool.write_text(UNSHARE)
            tool.chmod(0o755)
            done = subprocess.run([sys.executable, "-c", AS_ROOT, "now", "steps"], cwd=ROOT, capture_output=True, text=True,
                                  timeout=60, env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}"})
        self.assertEqual(done.returncode, 0, done.stderr)
        said = json.loads(done.stdout)
        self.assertEqual(said["shared"], [])
        self.assertIn("--inside", said["command"])


if __name__ == "__main__":
    unittest.main()
