"""A fault of the shield that a live server showed and a fresh start hid, now mended.

After an update of OpenSSL, nginx still uses the older file, which Linux shows as
"... (deleted)". `status` and the rehearsal then said that nginx has no shared
OpenSSL 3. And its name belongs to the newer file by then, so the version must
come from the file that nginx has mapped.
Run: python3 -m unittest discover -s demo/live/tests
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shield"))
from nginx import Refused, Server  # noqa: E402

LIBRARY = "/usr/lib/x86_64-linux-gnu/libcrypto.so.3"
FILES = {"/proc/7/map_files/7f00-7f01": b"OpenSSL 3.0.13 30 Jan 2024",
         f"/proc/7/root{LIBRARY}": b"OpenSSL 3.0.99 the file on the disk"}


def says(maps):
    """What the shield says of a process with these files, in words."""
    server = Server.__new__(Server)
    server.master = 7
    with mock.patch.object(Path, "read_text", lambda _: maps), \
            mock.patch.object(Path, "read_bytes", lambda path: FILES[str(path)]):
        try:
            return server.openssl()
        except Refused as refused:
            return str(refused)


class AfterAnUpdateOfOpenSSL(unittest.TestCase):
    def test_before_the_update(self):
        self.assertEqual(says(f"7f00-7f01 r-xp 0 08:00 5 {LIBRARY}\n"), "3.0.99")

    def test_after_the_update(self):
        self.assertEqual(says(f"7f00-7f01 r-xp 0 08:00 5 {LIBRARY} (deleted)\n"), "3.0.13")


if __name__ == "__main__":
    unittest.main()
