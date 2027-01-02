"""The customers of a busy server, on a small TLS server made here in the place of nginx.
Needs no Virtax and no nginx. Run: python3 -m unittest discover -s demo/busy/tests"""

import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import busy  # noqa: E402

PAGE = b"HTTP/1.1 200 OK\r\nContent-Length: 6\r\n\r\na page"


class Web:
    """A small TLS server that answers as nginx would, and counts."""

    def __init__(self, folder):
        names = [f"{folder}/{name}" for name in ("own", "cert")]
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=demo",
                        "-keyout", names[0], "-out", names[1]], check=True, capture_output=True)
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(names[1], names[0])
        self.listener = socket.create_server(("127.0.0.1", 0), backlog=64)
        self.address, self.answers, self.resumed = self.listener.getsockname(), Counter(), 0
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                plain, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(plain,), daemon=True).start()

    def _serve(self, plain):
        try:
            with self.context.wrap_socket(plain, server_side=True) as client:
                who = client.getpeername()[1]
                self.resumed += client.session_reused
                while client.recv(4096):
                    self.answers[who] += 1
                    client.sendall(PAGE)
        except OSError:
            pass


class Customers(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.web = Web(folder.name)
        self.addCleanup(self.web.listener.close)
        server = SimpleNamespace(master=1, processes=lambda: [1, 2, 3])
        for name, other in (("sockets", lambda _: range(len(self.web.answers))),):
            patch = mock.patch.object(busy.mission, name, other)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(busy.mission.shield, "tls_ports", lambda _: ([self.web.address], []))
        patch.start()
        self.addCleanup(patch.stop)
        self.make = lambda *numbers: self._made(busy.Busy(server, *numbers))

    def _made(self, customers):
        self.addCleanup(lambda: [client.socket.close() for client in customers.old])
        return customers

    def test_those_who_stay_got_their_pages_and_still_get_one(self):
        customers = self.make(6, 0)
        self.assertEqual(len(customers.old), 6)
        self.assertEqual([self.web.answers[port] for port in customers.ports], [busy.PAGES] * 6)
        self.assertEqual(customers.cut_off(), [])

    def test_those_who_left_hold_nothing_and_are_recognised(self):
        customers = self.make(4, 12)
        self.assertEqual(len(customers.old), 4)
        self.assertEqual(len(self.web.answers), 1 + 12 + 4)
        self.assertEqual(customers.recognised(), busy.RETURNING)
        self.assertEqual(self.web.resumed, busy.RETURNING)

    def test_a_server_that_forgot_the_sessions_recognises_nobody(self):
        customers = self.make(4, 8)
        with tempfile.TemporaryDirectory() as folder:
            other = Web(folder)
            self.addCleanup(other.listener.close)
            customers.address = other.address
            self.assertEqual(customers.recognised(), 0)

    def test_a_connection_that_ended_is_found(self):
        customers = self.make(5, 0)
        customers.old[2].socket.shutdown(socket.SHUT_RDWR)
        self.assertEqual(customers.cut_off(), ["1 of 5 old connections cut off"])

    def test_who_is_recognised_does_not_depend_on_which_connections_were_cut(self):
        customers = self.make(5, 0)
        for client in customers.old:
            client.socket.shutdown(socket.SHUT_RDWR)
        customers.cut_off()
        self.assertEqual(customers.recognised(), busy.RETURNING)

    def test_a_worker_without_customers_gets_some_or_it_stops(self):
        with mock.patch.object(busy.mission, "sockets", lambda _: []), \
                mock.patch.object(busy.mission, "MOST", 3), self.assertRaises(SystemExit):
            self.make(1, 0)


class Words(unittest.TestCase):
    def test_states(self):
        self.assertEqual(busy.customers_of("open-400"), (400, 0))
        self.assertEqual(busy.customers_of("past-1000"), (busy.STAY, 1000))
        for wrong in ("open", "open-", "closed-4", "open-4x"):
            with self.assertRaises(ValueError):
                busy.customers_of(wrong)

    def test_futures_are_spread_evenly_and_never_twice(self):
        self.assertEqual(busy.spread(53, 53), list(range(53)))
        self.assertEqual(busy.spread(53, 6), [0, 8, 17, 26, 35, 44])
        for count in (0, 54):
            with self.assertRaises(ValueError):
                busy.spread(53, count)

    def test_the_index_becomes_the_step_and_the_note_tells_who_came_back(self):
        customers = SimpleNamespace(recognised=lambda: 7, sessions=range(8))
        with mock.patch.object(Path, "read_text", lambda _: str(list(range(52)))), \
                mock.patch.object(busy.timed, "one", lambda *words: (True, f"step {words[3]}", {"run": 1})):
            found = busy.finish(customers, 1, {"nginx": 2}, "now", 6, 3)
        self.assertEqual(found, (True, "step 26; 7 of 8 returning customers recognised", {"nginx": 2, "run": 1}))


if __name__ == "__main__":
    unittest.main()
