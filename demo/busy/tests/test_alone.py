"""alone.sh without root: the commands that need it are replaced by ones that print their words.
Run: python3 -m unittest discover -s demo/busy/tests"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


class Alone(unittest.TestCase):
    def test_the_program_runs_in_the_mounted_root_with_all_its_words(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / "space").mkdir()
            # In place of the commands that need root. `unshare` runs what follows its options.
            words = {"ip": "", "mount": 'echo "mount $*"', "chroot": 'echo "chroot $*"',
                     "unshare": 'while [ "${1#-}" != "$1" ]; do shift; done; exec "$@"'}
            for command, text in words.items():
                (folder / command).write_text(f"#!/bin/sh\n{text}\n")
                (folder / command).chmod(0o755)
            said = subprocess.run(
                ["sh", HERE / "alone.sh", "/base", folder / "space", "open-20", "now", "53", "7"], check=True,
                capture_output=True, text=True, env={"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}).stdout
        mounted = next(line.split()[-1] for line in said.splitlines() if "overlay" in line)
        self.assertEqual(said.splitlines()[-1],
                         f"chroot {mounted} python3 -B /opt/busy/busy.py given open-20 now 53 7")


if __name__ == "__main__":
    unittest.main()
