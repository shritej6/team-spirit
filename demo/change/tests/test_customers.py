"""The order book and its customers, as plain programs on this computer. An honest run breaks
no rule, and each planted fault is in what the customers wrote down."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import book  # noqa: E402
import client  # noqa: E402


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as door:
        return door.getsockname()[1]


class Forgets(book.Book):
    """A book that loses every tenth order, and says nothing."""

    def write(self, event):
        if event.get("n", 1) % 10:
            super().write(event)


class Site(unittest.TestCase):
    """Machines a to d. a asks b, and b asks c."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.ports, self.books = Path(folder.name), {name: free_port() for name in "abcd"}, {}
        for name in "abcd":
            self.begin(name)

    def begin(self, name, kind=book.Book):
        peer = {"a": "b", "b": "c"}.get(name)
        made = kind(name, self.folder / name, book.Peer(f"127.0.0.1:{self.ports[peer]}") if peer else None)
        self.books[name] = server = book.serve(made, "127.0.0.1", self.ports[name])
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.stop, server)

    @staticmethod
    def stop(server):
        server.shutdown()
        server.server_close()

    def ask(self, name, *words):
        line = client.Line(f"127.0.0.1:{self.ports[name]}")
        try:
            return line.ask(*words)
        finally:
            line.close()

    def customers(self, meanwhile=lambda: None):
        """Runs client.py as the trials do. Returns the lines of both its files."""
        out = self.folder / "out"
        out.mkdir()
        words = [sys.executable, "-B", str(HERE.parent / "client.py"), str(out), *(f"127.0.0.1:{self.ports[name]}" for name in "acd")]
        with subprocess.Popen(words) as program:
            while not (out / "ready").exists():
                self.assertIsNone(program.poll())
                time.sleep(0.01)
            meanwhile()
            time.sleep(0.5)
            (out / "stop").touch()
            self.assertEqual(program.wait(30), 0)
        return [[json.loads(line) for line in (out / f"{name}.jsonl").read_text().splitlines()] for name in ("answers", "others")]

    def test_every_answer_is_written_down_and_kept(self):
        answers, others = self.customers(lambda: self.ask("b", "POST", "/to", {"v": 2}) and self.ask("a", "POST", "/to", {"v": 2}))
        last, orders = answers[-1], [line for line in answers if line["op"] == "add"]
        self.assertTrue(all(line["ok"] for line in answers + others))
        self.assertEqual(sorted(last["a"]), sorted(line["n"] for line in orders))
        self.assertEqual(sorted(last["a"]), sorted(last["b"]))
        self.assertEqual([last[name] for name in ("va", "vb", "vc", "vd")], [2, 2, 2, 1])     # b reached c, and nobody d
        for life, seq in (("life", "seq"), ("life_b", "seq_b")):
            self.assertEqual(len({line[life] for line in answers}), 1)
            self.assertEqual(len({line[seq] for line in answers}), len(answers))
        kept = [name for name in {line["c"] for line in orders} if sum(line["c"] == name for line in orders) > 1]
        self.assertEqual(len(kept), client.KEPT)

    def test_an_order_that_is_forgotten_is_seen_at_the_end(self):
        self.stop(self.books["b"])
        self.begin("b", Forgets)
        answers, _ = self.customers()
        lost = {line["n"] for line in answers if line["op"] == "add"} - set(answers[-1]["b"])
        self.assertTrue(lost and all(number % 10 == 0 for number in lost), lost)

    def test_a_lost_connection_is_written_down_and_has_a_new_number_afterwards(self):
        def cut():
            server = self.books["a"]
            server.server_close()
            ThreadingHTTPServer.shutdown(server)
            server.handle_error = lambda *_: None
            server.book.answer = lambda *_: 1 / 0          # its open connections end without an answer
            time.sleep(0.2)
            self.begin("a")
        answers, _ = self.customers(cut)
        failed = [line for line in answers if not line["ok"]]
        self.assertTrue(failed and all(line["err"] for line in failed))
        for line in failed:
            self.assertFalse([one for one in answers if one["c"] == line["c"] and one["t0"] > line["t0"]])
        self.assertEqual(len({line["life"] for line in answers if line["ok"]}), 2)            # its memory was lost
        known = {line["n"] for line in answers if line["ok"] and line["op"] == "add"}
        self.assertLessEqual(known, set(answers[-1]["a"]))                                    # and its orders were not


class File(unittest.TestCase):
    def test_a_line_that_was_cut_off_is_not_an_order(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "book")
            first = book.Book("b", path)
            first.write({"n": 7})
            first.write({"v": 2})
            path.write_bytes(path.read_bytes() + b'{"n": 8')
            again = book.Book("b", path)
            again.write({"n": 9})
            self.assertEqual((again.orders, again.v), ([7, 9], 2))
            self.assertNotEqual(again.life, first.life)
            self.assertEqual(book.Book("b", path).orders, [7, 9])

    def test_an_order_that_comes_twice_is_told_twice(self):
        with tempfile.TemporaryDirectory() as folder:
            one = book.Book("b", Path(folder, "book"))
            for _ in range(2):
                one.answer("POST", "/add", {"n": 7})
            self.assertEqual(one.answer("GET", "/all", None)["orders"], [7, 7])

    def test_the_program_runs_from_one_argument(self):
        """A machine gets its text as an argument, and not as a file."""
        with tempfile.TemporaryDirectory() as folder:
            port = free_port()
            program = subprocess.Popen([sys.executable, "-u", "-c", Path(book.__file__).read_text(), "d"],
                                       env={**os.environ, "BOOK_PORT": str(port), "BOOK_FILE": f"{folder}/book"})
            self.addCleanup(program.wait)
            self.addCleanup(program.kill)
            for _ in range(200):
                try:
                    self.assertEqual(client.Line(f"127.0.0.1:{port}").ask("GET", "/who")["v"], 1)
                    return
                except OSError:
                    time.sleep(0.02)
            self.fail("it does not answer")


if __name__ == "__main__":
    unittest.main()
