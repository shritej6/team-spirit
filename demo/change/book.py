"""The order book of one machine, behind its nginx. Two machines serve one site: `a` takes
an order and hands it on to `b`, and both write it to their own file before the customer
gets an answer. So an answer is a promise of both machines.

Each answer says what the machine is at that moment:
- its version: 2 when its nginx gives new customers the quantum-safe key exchange, else 1.
  The book asks nginx itself (shield/probe.py), so nobody has to be believed.
- its life: a random word from the start of this program. Another word means: it was started again.
- its number: how many answers this life has given. The same number twice: it lives twice.

usage: book.py FILE [NEXT_HOST]      NEXT_HOST: the nginx of machine b, for machine a only
  POST /add {"n": 7}   writes the order, here and in the next machine
  GET /version         changes nothing
  GET /all             all orders of each machine
"""
import json
import os
import secrets
import ssl
import sys
import threading
from http.client import HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
# In this repository the shield is two folders up. In a machine all is in /opt.
sys.path[:0] = [str(HERE.parent / "shield"), str(HERE.parents[1] / "shield")]
import probe  # noqa: E402

PORT, PATIENCE = 8000, 120               # seconds: a machine that is held answers late, and is not lost
OLD, NEW = 1, 2
LOST = (OSError, HTTPException, ValueError, KeyError, probe.NoAnswer)


def version(address):
    """Which of the two versions the nginx at this address is now."""
    return NEW if probe.ask(address, list(probe.GROUPS), [probe.NEW, "X25519"], timeout=PATIENCE)[0] == probe.NEW else OLD


class Book:
    """The orders of this machine: one number in each line of a file."""

    def __init__(self, path):
        self.path, self.life, self.answers = Path(path), secrets.token_hex(8), 0
        self.lock = threading.Lock()

    def add(self, number):
        """Writes an order. It is on the disk when this returns."""
        with self.lock, self.path.open("a") as file:
            file.write(f"{int(number)}\n")
            file.flush()
            os.fsync(file.fileno())

    def all(self):
        """Every order in the file, also one that is there twice."""
        with self.lock:
            return [int(line) for line in self.path.read_text().split()] if self.path.exists() else []

    def next_number(self):
        with self.lock:
            self.answers += 1
            return self.answers


class Next:
    """The machine that `a` hands its orders on to, over TLS and through its nginx."""

    def __init__(self, address):
        self.address = address
        self.context = ssl.create_default_context()
        self.context.check_hostname, self.context.verify_mode = False, ssl.CERT_NONE  # a test certificate

    def ask(self, method, path, body=None):
        """One request on a connection of its own. Never sent a second time: an order could be there twice."""
        line = HTTPSConnection(*self.address, timeout=PATIENCE, context=self.context)
        try:
            line.request(method, path, body, {"Connection": "close"})
            answer = line.getresponse()
            text = answer.read()
            if answer.status != 200:
                raise OSError(f"the next machine answered {answer.status}: {text[:200]!r}")
            return json.loads(text)
        finally:
            line.close()


class Site:
    """What one machine answers. `after` is the next machine, or None."""

    def __init__(self, book, own, after=None):
        self.book, self.own, self.after = book, own, after

    def both(self):
        """The versions of both machines at one moment. They are read one after the other, so
        this machine is asked again: if it changed in between, the pair was never true."""
        mine = version(self.own)
        while True:
            other, again = self.after.ask("GET", "/version"), version(self.own)
            if again == mine:
                return mine, other["va"]
            mine = again

    def reply(self, method, path, body):
        """The answer to one request, as a dictionary. None: there is no such page."""
        other, facts = {}, {}
        if (method, path) == ("POST", "/add"):
            number = int(json.loads(body)["n"])
            self.book.add(number)
            other = self.after.ask(method, path, body) if self.after else {}
            facts = {"n": number}
        elif (method, path) == ("GET", "/all"):
            other = self.after.ask(method, path) if self.after else {}
            facts = {"a": self.book.all(), "b": other.get("a")}
        elif (method, path) != ("GET", "/version"):
            return None
        mine, theirs = self.both() if self.after and other else (version(self.own), None)
        return {**facts, "va": mine, "vb": theirs, "life": self.book.life, "seq": self.book.next_number(),
                "life_b": other.get("life"), "seq_b": other.get("seq")}


class Handler(BaseHTTPRequestHandler):
    """Gives each request to the Site. nginx keeps its connections to this program open."""
    protocol_version = "HTTP/1.1"
    wbufsize = -1                         # one packet for head and text: two would wait for each other
    site = None

    def _answer(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            reply = self.site.reply(self.command, self.path, body)
            code = 404 if reply is None else 200
        except LOST as error:             # the customer hears that it failed, and is never told a guess
            code, reply = 502, {"error": f"{type(error).__name__} {error}"}
        text = json.dumps(reply).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    do_GET = do_POST = _answer            # noqa: N815 - the names that http.server calls

    def log_message(self, *_):
        """Quiet: the customers write down every answer."""


def serve(path, after=None, port=PORT, own=("127.0.0.1", 443)):
    """The server, ready to run. Only nginx on the same machine can reach it."""
    site = Site(Book(path), own, Next(after) if after else None)
    return ThreadingHTTPServer(("127.0.0.1", port), type("Handler", (Handler,), {"site": site}))


if __name__ == "__main__":
    serve(sys.argv[1], (sys.argv[2], 443) if sys.argv[2:] else None).serve_forever()
