"""The control file as a killed upgrade can leave it. Runs anywhere.

The control file is the page that all nginx processes share: a magic number, the
mode (1 is on) and the groups. agent/agent.c and nginx.py describe the same bytes."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nginx import CONTROL, MAGIC, Refused, Server  # noqa: E402

WHOLE = CONTROL.pack(MAGIC, 0, b"X25519MLKEM768:X25519")


class Control(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = Server.__new__(Server)      # without __init__, which needs a running nginx
        self.server.home = Path(folder.name)

    def test_a_whole_file(self):
        self.server.control.write_bytes(WHOLE)
        for mode in (1, 1, 0):
            self.server.set_mode(mode)
            self.assertEqual(self.server.control.read_bytes(), WHOLE[:4] + bytes([mode, 0, 0, 0]) + WHOLE[8:])
            self.assertEqual(self.server.groups(), ["X25519MLKEM768", "X25519"])

    def test_a_file_that_was_never_filled_is_left_as_it_is(self):
        for data in (b"", WHOLE[:1], WHOLE[:4], WHOLE[:8], WHOLE[:100], WHOLE[:-1], WHOLE + b"x", bytes(len(WHOLE))):
            with self.subTest(len(data)):
                self.server.control.write_bytes(data)
                for mode in (0, 1):
                    self.server.set_mode(mode)
                self.assertEqual(self.server.control.read_bytes(), data)
                with self.assertRaisesRegex(Refused, "the control file is damaged"):
                    self.server.groups()

    def test_no_file(self):
        self.server.set_mode(0)
        self.assertFalse(self.server.control.exists())
        with self.assertRaisesRegex(Refused, "the control file is damaged"):
            self.server.groups()


if __name__ == "__main__":
    unittest.main()
