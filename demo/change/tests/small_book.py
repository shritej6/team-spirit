"""A small program for the machines of a trial. Only good enough to test the trials: the
real one is demo/change/book.py.

usage: small_book.py NAME          (environment: BOOK_PORT, BOOK_PEER=HOST:PORT, BOOK_MEMORY)
a keeps orders and asks b for each. b keeps them too. c and d only know their version.
POST /add {"n"}   in a: writes n in a and b, then answers
GET  /all         in a: the numbers in a and in b. In the others: what they know
POST /to  {"v"}   another version in memory and in the file. b asks c to do the same, and
                  so the copy of b touches c, which nobody named
Each answer has the version, `life` (made once, at the start) and `seq`, both only in memory.
BOOK_MEMORY is for the fake cluster: a file with the whole memory, so that a copy can go on.
"""
import http.client
import json
import os
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PATIENCE = 110


class Book:
    def __init__(self, name):
        self.name, self.lock = name, threading.Lock()
        self.memory = os.environ.get("BOOK_MEMORY")
        self.store = None if self.memory else Path("/book")
        self.peer, self.line = os.environ.get("BOOK_PEER"), None
        if self.memory and Path(self.memory).exists():
            self.state = json.loads(Path(self.memory).read_text())
        else:
            self.state = {"life": uuid.uuid4().hex[:12], "seq": 0, "v": 1, "ids": []}
        self.keep()

    def keep(self):
        """What was written is on the disk before the answer leaves."""
        path = Path(self.memory) if self.memory else self.store
        new = path.with_suffix(".new")
        with open(new, "w", encoding="utf-8") as file:
            # The numbers and the version are data. life and seq are memory, kept by the fake only.
            file.write(json.dumps(self.state if self.memory else {key: self.state[key] for key in ("v", "ids")}))
            file.flush()
            if not self.memory:
                os.fsync(file.fileno())
        new.rename(path)

    def ask(self, method, path, body=None):
        """Asks the next machine, on one connection that stays open. It waits, and asks again."""
        end = time.monotonic() + PATIENCE
        while True:
            try:
                if self.line is None:
                    host, port = self.peer.split(":")
                    self.line = http.client.HTTPConnection(host, int(port), timeout=PATIENCE)
                self.line.request(method, path, json.dumps(body) if body else None)
                answer = self.line.getresponse()
                said = answer.read()
                if answer.status != 200:
                    raise OSError(f"{path}: {answer.status}")
                return json.loads(said)
            except (OSError, http.client.HTTPException):
                self.line = None
                if time.monotonic() > end:
                    raise
                time.sleep(0.05)

    def add(self, number):
        if number not in self.state["ids"]:     # asked again after a lost connection
            self.state["ids"].append(number)
            self.keep()
        return self.ask("POST", "/add", {"n": number}) if self.name == "a" else {}

    def to(self, version):
        if self.name == "b":
            self.ask("POST", "/to", {"v": version})
        self.state["v"] = version
        return {}

    def answer(self, path, body):
        """One request. One at a time, so that `seq` has the order of the answers."""
        with self.lock:
            other = {}
            if path == "/add":
                other = self.add(body["n"])
            elif path == "/to":
                other = self.to(body["v"])
            elif self.name == "a":
                other = self.ask("GET", "/all")
            self.state["seq"] += 1
            self.keep()
            mine = {"v": self.state["v"], "life": self.state["life"], "seq": self.state["seq"]}
            if self.name != "a":
                return mine | ({"ids": self.state["ids"]} if path == "/all" else {})
            if path == "/to":
                return mine
            said = {"va": mine["v"], "vb": other["v"], "life": mine["life"], "seq": mine["seq"],
                    "life_b": other["life"], "seq_b": other["seq"]}
            return said | ({"a": self.state["ids"], "b": other["ids"]} if path == "/all" else {})


class Door(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, body):
        try:
            code, said = 200, json.dumps(self.server.book.answer(self.path, body))
        except (OSError, http.client.HTTPException) as error:
            code, said = 503, json.dumps({"error": str(error)})
        self.send_response(code)
        self.send_header("Content-Length", str(len(said)))
        self.end_headers()
        self.wfile.write(said.encode())

    def do_GET(self):
        self.reply(None)

    def do_POST(self):
        self.reply(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

    def log_message(self, *_):
        """Says nothing: the client keeps the record."""


def main(name):
    server = ThreadingHTTPServer(("", int(os.environ.get("BOOK_PORT", "8000"))), Door)
    server.daemon_threads = True
    server.disable_nagle_algorithm = True
    server.book = Book(name)
    if server.book.memory:
        Path(server.book.memory).with_suffix(".pid").write_text(str(os.getpid()))
    server.serve_forever()


if __name__ == "__main__":
    main(sys.argv[1])
