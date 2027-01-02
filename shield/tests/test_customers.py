"""Tests the customers of demo/upgrade/mission.py, which judge a killed upgrade.

A cut connection, a wrong page, a client that connected again and a dead main
process must each be told apart. Needs root: run scripts/test-shield.sh."""
import os
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest

import linux
from bench import SHIELD, Nginx, wait_for

sys.path.insert(0, str(SHIELD.parent / "demo/upgrade"))
import mission  # noqa: E402
from nginx import Server  # noqa: E402
from trial import Client  # noqa: E402

PAGE = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nhi"


class Reconnects(Client):
    """A planted fault: a client that connects again by itself, and so hides a cut connection."""

    def __init__(self, address):
        super().__init__(address)
        self.address = address

    def fetch(self):
        try:
            return super().fetch()
        except mission.LOST:
            self.socket = Client(self.address).socket
            return super().fetch()


class OneAnswer:
    """A server that closes each connection after one answer, and counts them."""

    def __init__(self, folder):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-nodes", "-days", "2", "-subj", "/CN=localhost", "-keyout", f"{folder}/private",
                        "-out", f"{folder}/crt"], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(f"{folder}/crt", f"{folder}/private")
        self.listener, self.accepted = socket.create_server(("127.0.0.1", 0)), 0
        self.address = self.listener.getsockname()
        threading.Thread(target=self._serve, args=[context], daemon=True).start()

    def _serve(self, context):
        while True:
            try:
                raw, _ = self.listener.accept()
            except OSError:
                return
            self.accepted += 1
            with context.wrap_socket(raw, server_side=True) as one:
                one.recv(4096)
                one.sendall(PAGE)


class OurClient(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = OneAnswer(folder.name)
        self.addCleanup(self.server.listener.close)

    def ask_twice(self, kind):
        client = kind(self.server.address)
        port, page = client.socket.getsockname()[1], client.fetch()
        return mission.ask(client, page, port)

    def test_it_never_connects_again_by_itself(self):
        self.assertEqual(self.ask_twice(Client), mission.CUT)
        self.assertEqual(self.server.accepted, 1)

    def test_one_that_does_is_seen(self):
        self.assertEqual(self.ask_twice(Reconnects), mission.AGAIN)
        self.assertEqual(self.server.accepted, 2)


@linux.only
class OnNginx(unittest.TestCase):
    def setUp(self):
        self.nginx = Nginx()
        self.addCleanup(self.nginx.close)

    def customers(self, connect=Client):
        """Customers that have already asked once, before anything happens."""
        customers = mission.Customers(Server(self.nginx.pid), connect)
        customers.ask_before()
        return customers

    def test_nothing_wrong_and_every_request_counted(self):
        customers = self.customers()
        every = len(customers.old)
        self.assertEqual(customers.cut_off() + customers.main_process(), [])
        self.assertEqual(customers.counts(), f"old connections: {every} requests answered before the upgrade, "
                                             f"{every} of {every} after; new customers: 8 of 8 served")

    def test_who_asks_by_itself_has_its_requests_to_itself(self):
        """As demo/same does: it uses the clients, and compares nginx's log."""
        customers = mission.Customers(Server(self.nginx.pid))
        self.assertEqual({client.fetch() for client in customers.old}, {customers.page})
        self.assertEqual(customers.cut_off(), [])
        every = len(customers.old)
        self.assertEqual(customers.counts(), f"old connections: {every} of {every} after; "
                                             "new customers: 8 of 8 served")

    def test_a_wrong_page_is_not_a_cut_connection(self):
        customers = self.customers()
        (self.nginx.home / "a.test/index.html").write_text("other")
        every = len(customers.old)
        self.assertEqual(customers.cut_off(), [f"{every} of {every} old connections got a wrong page",
                                               "8 of 8 new customers got a wrong page"])

    def test_a_cut_connection_and_a_hidden_one(self):
        for connect, words in ((Client, "old connections cut off"), (Reconnects, "old customers had to connect again")):
            customers = self.customers(connect)
            before = self.nginx.workers()
            os.kill(before[0], signal.SIGKILL)
            wait_for(lambda: len(self.nginx.workers()) == 2 and self.nginx.workers() != before)
            (problem,) = customers.cut_off()
            self.assertRegex(problem, rf"^[1-9]\d* of {len(customers.old)} {words}$")

    def test_a_page_from_workers_whose_main_process_is_dead(self):
        """Every customer is served, and still this must fail."""
        customers, workers = self.customers(), self.nginx.workers()
        os.kill(self.nginx.pid, signal.SIGKILL)
        wait_for(lambda: not self.nginx.running())
        try:
            self.assertEqual(customers.cut_off(), [])
            self.assertEqual(customers.main_process(),
                             ["nginx's main process is dead, and its workers still serve pages"])
        finally:
            for pid in workers:
                os.kill(pid, signal.SIGKILL)
        wait_for(lambda: mission.ask_new(customers.address, customers.page) == mission.CUT)
        self.assertIn("8 of 8 new customers not served", customers.cut_off())
        self.assertEqual(customers.main_process(), ["nginx's main process is dead"])


if __name__ == "__main__":
    unittest.main()
