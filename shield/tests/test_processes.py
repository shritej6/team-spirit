"""nginx starts and ends workers at any moment, also while the shield looks.
Runs anywhere, with a folder that stands for /proc."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nginx  # noqa: E402

MASTER, WORKER = 7, 8
LISTENS = "0: 0100007F:01BB 00000000:0000 0A 0:0 0:0 0 0 0 55 1"  # 127.0.0.1:443, socket 55


class Processes(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.proc = Path(folder.name)
        for pid in (MASTER, WORKER):
            (self.proc / f"{pid}/fd").mkdir(parents=True)
        os.symlink("socket:[55]", self.proc / f"{MASTER}/fd/3")
        (self.proc / f"{MASTER}/net").mkdir()
        (self.proc / f"{MASTER}/net/tcp").write_text(f"head\n{LISTENS}\n")
        self.server = nginx.Server.__new__(nginx.Server)
        self.server.master = MASTER
        for patch in (mock.patch.object(nginx, "Path", lambda path: self.proc / path.removeprefix("/proc/")),
                      mock.patch.object(self.server, "processes", lambda: [MASTER, WORKER])):
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_worker_that_is_there(self):
        self.assertEqual(self.server.listening(), [("127.0.0.1", 443)])

    def test_a_worker_that_ends_while_the_shield_looks(self):
        (self.proc / f"{WORKER}/fd").rmdir()
        self.assertEqual(self.server.listening(), [("127.0.0.1", 443)])

    def test_an_nginx_that_ends_is_said_and_not_taken_for_one_without_ports(self):
        (self.proc / f"{MASTER}/fd/3").unlink()
        (self.proc / f"{MASTER}/fd").rmdir()
        with self.assertRaisesRegex(nginx.Refused, "nginx has ended"):
            self.server.listening()


if __name__ == "__main__":
    unittest.main()
