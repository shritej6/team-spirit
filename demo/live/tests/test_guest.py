"""The parts that run in the machines: the door to the outside, the count of the customers
outside, and the download. Run: python3 -m unittest discover -s demo/live/tests"""
import json
import socket
import sys
import tempfile
import unittest
from http.client import HTTPException
from io import BytesIO
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import guest  # noqa: E402
import outside  # noqa: E402
import states  # noqa: E402


class Door(unittest.TestCase):
    def test_an_open_door_is_seen_and_a_closed_one_too(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with mock.patch.object(guest, "RUN", Path(folder.name)), socket.create_server(("127.0.0.1", 0)) as server:
            guest.write("door", server.getsockname())
            self.assertTrue(guest.door_is_open())
            server.close()
            self.assertFalse(guest.door_is_open())


class Tally(unittest.TestCase):
    def test_a_request_across_a_change_counts_for_both(self):
        tally = outside.Tally()
        tally.add("before", "good", 0.001)
        tally.now = "saved"
        tally.add("before", "good", 0.2)
        seen = tally.facts()
        self.assertEqual(seen["before"]["answers"], {"good": 2})
        self.assertEqual(seen["saved"], {"answers": {"good": 1}, "longest_ms": 200.0, "slow": 1})

    def test_a_lost_connection_is_counted_and_not_replaced(self):
        client, tally = mock.Mock(), outside.Tally()
        client.socket.getsockname.return_value = ("127.0.0.1", 5)
        client.fetch.side_effect = ["page", HTTPException("gone")]
        outside.customer(client, "page", tally)
        self.assertEqual(json.loads(json.dumps(tally.facts()["before"]["answers"])), {"good": 1, "cut off": 1})


class Downloads(unittest.TestCase):
    def finish(self, came):
        """What a customer says of a download when these bytes came and not the whole file."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        big = Path(folder.name) / "big"
        big.write_bytes(b"all of it")
        download = states.Download.__new__(states.Download)
        download.answer, download.sum, download.got, download.size = BytesIO(came), states.hashlib.sha256(), 0, 9
        with mock.patch.object(states, "BIG", big):
            return download.finish()

    def test_only_the_whole_file_is_right(self):
        self.assertEqual(self.finish(b"all of it"), [])
        self.assertIn("4 of 9 bytes", self.finish(b"all ")[0])
        self.assertIn("wrong", self.finish(b"all of-it")[0])


class States(unittest.TestCase):
    def test_every_state_has_a_place_in_the_table(self):
        import summary
        self.assertEqual(sorted(states.MAKERS), sorted(summary.ORDER))


if __name__ == "__main__":
    unittest.main()
