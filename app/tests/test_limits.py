"""What a failed machine or an app that was ended may not do to this server."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
import unittest.mock
from pathlib import Path

from app import cluster


class Output(unittest.TestCase):
    """The program in a failed machine wrote what is read here, and may have written anything."""

    def vx(self, program: str) -> None:
        """Puts a `vx` in the path that runs `program` in place of a machine's command."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        vx = Path(folder.name) / "vx"
        vx.write_text(f"#!{sys.executable}\nimport sys, time\n{program}\n")
        vx.chmod(0o755)
        path = unittest.mock.patch.dict(os.environ, {"PATH": f"{folder.name}:{os.environ['PATH']}"})
        path.start()
        self.addCleanup(path.stop)

    def test_much_output_does_not_fill_the_memory_and_its_end_is_kept(self) -> None:
        self.vx("for _ in range(40): sys.stdout.write('x' * 1_000_000)\nprint('the end\\x01/opt', end='')\nsys.exit(3)")
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        said = cluster.inside("m", "cat /log", "/")
        self.assertLess(tracemalloc.get_traced_memory()[1], 2_000_000)
        self.assertEqual((said["code"], said["folder"], len(said["output"])), (3, "/opt", cluster.MOST_TEXT))
        self.assertTrue(said["output"].endswith("xthe end"))

    def test_output_without_an_end_is_stopped_in_time(self) -> None:
        self.vx("while True: sys.stdout.write('x' * 1000)")
        began = time.monotonic()
        with unittest.mock.patch.object(cluster, "PATIENCE", 1), self.assertRaises(subprocess.TimeoutExpired):
            cluster.inside("m", "yes", "/")
        self.assertLess(time.monotonic() - began, 8)

    def test_letters_of_many_bytes_are_cut_whole(self) -> None:
        self.vx("sys.stdout.buffer.write('é'.encode() * 50_000 + b'\\x01/')")
        self.assertEqual(cluster.inside("m", "x", "/")["output"], "é" * cluster.MOST_TEXT)


if __name__ == "__main__":
    unittest.main()
