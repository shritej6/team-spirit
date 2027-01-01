"""A fault of the shield that a live server shows and a fresh start hides. It is not
ours to mend (shield/nginx.py, `openssl`), so this test is expected to fail. Once the
shield is mended, it says "unexpected success": then take the mark away.

After an update of OpenSSL, nginx still uses the older file, which Linux shows as
"... (deleted)". `status` and the rehearsal then say that nginx has no shared
OpenSSL 3. That is not true, and `apply` works there.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shield"))
from nginx import Refused, Server  # noqa: E402

LIBRARY = "/usr/lib/x86_64-linux-gnu/libcrypto.so.3"


def says(maps):
    """What the shield says of a process with these files, in words."""
    server = Server.__new__(Server)
    server.master = 7
    with mock.patch.object(Path, "read_text", lambda _: maps), \
            mock.patch.object(Path, "read_bytes", lambda _: b"OpenSSL 3.0.13 30 Jan 2024"):
        try:
            return server.openssl()
        except Refused as refused:
            return str(refused)


class AfterAnUpdateOfOpenSSL(unittest.TestCase):
    def test_before_the_update(self):
        self.assertEqual(says(f"7f00-7f01 r-xp 0 08:00 5 {LIBRARY}\n"), "3.0.13")

    @unittest.expectedFailure
    def test_after_the_update(self):
        self.assertNotIn("does not use a shared OpenSSL 3", says(f"7f00-7f01 r-xp 0 08:00 5 {LIBRARY} (deleted)\n"))


if __name__ == "__main__":
    unittest.main()
