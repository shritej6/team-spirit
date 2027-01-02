"""The order book of each machine in the tests of `vx change`. Customers give their orders to
machine a. a writes an order to its own file, hands it on to b, which writes it too, and only
then the customer gets an answer. So an answer is a promise of both machines.

usage: book.py NAME        NAME is a, b, c or d. Environment: BOOK_PORT, 8000 unless given,
                           and BOOK_PEER=HOST:PORT, the machine that this one asks
  POST /add {"n": 7}   a and b write the order
  POST /to {"v": 2}    the change: another version, in memory and in the file. b asks its peer to
                       do the same, so the copy of b reaches a machine that nobody named
  GET  /all            the orders of the machine. a also tells those of b
  GET  /who            changes nothing
Each answer says which machine gave it:
- v     its version, 1 is old and 2 is new
- life  a random word from the start of this program. Another word means: its memory was lost
- seq   how many answers this life has given. The same number twice means: it lives twice
a tells its own as va, life and seq, and those of b as vb, life_b and seq_b.

Only one request is answered at a time, so `seq` has the order of the answers. The program is
one file with nothing but Python's own library, because a machine gets it as one argument.
"""
import http.client
import json
import os
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PATIENCE = 120                            # seconds: a machine that is held answers late, and is not lost
LOST = (OSError, http.client.HTTPException, ValueError, KeyError)


class Peer:
    """The machine that this one asks, over one connection that stays open."""

    def __init__(self, address):
        host, _, port = address.rpartition(":")
        self.host, self.port, self.line = host, int(port), None

    def connect(self):
        return http.client.HTTPConnection(self.host, self.port, timeout=PATIENCE)

    def ask(self, method, path, body=None):
        """The answer to one request. It is never sent a second time: an order could be written
        twice. When the connection is lost, the next request opens another one."""
        try:
            self.line = self.line or self.connect()
            self.line.request(method, path, json.dumps(body) if body else None)
            answer = self.line.getresponse()
            text = answer.read()
            if answer.status != 200:
                raise OSError(f"the next machine answered {answer.status}: {text[:200]!r}")
            return json.loads(text)
        except LOST:
            if self.line:
                self.line.close()
            self.line = None
            raise


class Book:
    """What one machine knows. The orders and the version are in its file, one line for each
    event. Its life and its count are in memory alone."""

    def __init__(self, name, path, peer=None):
        self.name, self.path, self.peer, self.lock = name, Path(path), peer, threading.Lock()
        self.life, self.seq, self.v, self.orders = secrets.token_hex(8), 0, 1, []
        whole = b""
        if self.path.exists():            # a last line that was cut off was never promised to anyone
            whole = self.path.read_bytes()
            whole = whole[:whole.rfind(b"\n") + 1]
        for line in whole.splitlines():
            self.know(json.loads(line))
        self.file = self.path.open("ab")
        self.file.truncate(len(whole))
        os.fsync(self.file.fileno())
        folder = os.open(self.path.parent, os.O_RDONLY)
        os.fsync(folder)                 # the name of a new file is in its folder
        os.close(folder)

    def know(self, event):
        """Takes one event into memory."""
        if "n" in event:
            self.orders.append(event["n"])
        else:
            self.v = event["v"]

    def write(self, event):
        """Notes one event. It is on the disk when this returns."""
        self.file.write(json.dumps(event).encode() + b"\n")
        self.file.flush()
        os.fsync(self.file.fileno())
        self.know(event)

    def who(self):
        """What this machine is now. Each call is one more answer of this life."""
        v, self.seq = self.version(), self.seq + 1
        return {"v": v, "life": self.life, "seq": self.seq}

    def version(self):
        return self.v

    def pair(self, other):
        """This machine and the next one in one answer."""
        mine = self.who()
        return {"va": mine["v"], "vb": other["v"], "life": mine["life"], "seq": mine["seq"],
                "life_b": other["life"], "seq_b": other["seq"]}

    def answer(self, method, path, body):
        """The answer to one request, or None when there is no such page."""
        with self.lock:
            match method, path:
                case "POST", "/add":
                    self.write({"n": int(body["n"])})
                    return self.pair(self.peer.ask(method, path, body)) if self.name == "a" else self.who()
                case "POST", "/to":
                    if self.name == "b" and self.peer:
                        self.peer.ask(method, path, body)
                    self.write({"v": int(body["v"])})
                    return self.who()
                case "GET", "/all" if self.name == "a":
                    other = self.peer.ask(method, path)
                    return {**self.pair(other), "a": self.orders, "b": other["orders"]}
                case "GET", "/all":
                    return {**self.who(), "orders": self.orders}
                case "GET", "/who":
                    return self.who()
        return None


class Door(BaseHTTPRequestHandler):
    """Gives each request to the book."""
    protocol_version = "HTTP/1.1"
    wbufsize = -1                         # head and text in one packet: two would wait for each other

    def reply(self):
        text = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            said = self.server.book.answer(self.command, self.path, json.loads(text or b"null"))
            code = 404 if said is None else 200
        except (*LOST, TypeError) as error:    # the customer hears that it failed, and never a guess
            code, said = 503, {"error": f"{type(error).__name__} {error}"}
        text = json.dumps(said).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    do_GET = do_POST = reply

    def log_message(self, *_):
        """Says nothing: the customers write down every answer."""


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128


def serve(book, host="", port=8000):
    """The server with this book, ready to run."""
    server = Server((host, port), Door)
    server.book = book
    return server


def main(name):
    peer = os.environ.get("BOOK_PEER")
    book = Book(name, os.environ.get("BOOK_FILE", "/book"), Peer(peer) if peer else None)
    serve(book, port=int(os.environ.get("BOOK_PORT", "8000"))).serve_forever()


if __name__ == "__main__":
    main(sys.argv[1])
