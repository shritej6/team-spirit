"""The customers of the site of two nginx machines: those of demo/change/client.py, over TLS,
and of two kinds. Old ones know only today's key exchange. New ones also offer the
quantum-safe one, and get it from a machine that was upgraded.
- Of the eight KEPT connections, which give orders to a, four are of each kind.
- Visitors of each kind come to a and to b all the time, each on a connection of its own.
  So the files show each machine as the outside sees it.

usage: customers.py FOLDER A B D       (each is ADDRESS:PORT of the nginx of one machine)
FOLDER/answers.jsonl is that of client.py. Its lines also have `who`, "old" or "new", and
`group`, the key exchange of the connection, as read from the first message of nginx.
FOLDER/visits.jsonl has a line for each visitor of a and b, with the machine as `m`, and the marks.
FOLDER/others.jsonl has the same for d, which nobody changes.
It is steered by lines on its standard input, and answers each on its standard output:
  mark WORDS   notes this moment in the visits, as op "mark", and prints it: time.monotonic_ns()
  end          ends as client.py does
"""
import json
import socket
import ssl
import sys
import time
from http.client import HTTPResponse
from pathlib import Path

HERE = Path(__file__).resolve().parent
# In this repository the shield is three folders up. In a machine all is in /opt.
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "shield"), str(HERE.parents[2] / "shield")]
import client  # noqa: E402
import probe  # noqa: E402

VISIT_PAUSE = 0.05                        # seconds between two visitors of one kind at one machine


class Line:
    """One TLS connection, with the calls of client.Line. It reads the key exchange from nginx's
    first message itself, because Python has no call for that before 3.15."""

    def __init__(self, address, who):
        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE  # a test certificate
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        if who == "old":
            context.set_ecdh_curve("X25519")
        host, _, port = address.rpartition(":")
        self.socket = socket.create_connection((host, int(port)), client.PATIENCE)
        self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.come, self.go, self.group = ssl.MemoryBIO(), ssl.MemoryBIO(), None
        self.tls = context.wrap_bio(self.come, self.go, server_hostname="localhost")
        try:
            self._until(self.tls.do_handshake)
        except BaseException:
            self.close()
            raise

    def _until(self, step):
        """Does one step of TLS, and carries its bytes to and from nginx until it is done."""
        while True:
            try:
                value = step()
                self.socket.sendall(self.go.read())
                return value
            except ssl.SSLWantReadError:
                self.socket.sendall(self.go.read())
            self.come.write(self._received() if self.group else self._first())

    def _first(self):
        """The first message of nginx. It is not encrypted, and says which key exchange nginx picked."""
        try:
            head = probe._read(self.socket, 5)
            text = probe._read(self.socket, int.from_bytes(head[3:], "big"))
            self.group = probe.parse_hello(text)[0] if head[0] == 22 else "refused"
        except (probe.NoAnswer, IndexError) as error:
            raise ConnectionError(f"no first message: {error}") from error
        return head + text

    def _received(self):
        data = self.socket.recv(65536)
        if not data:
            raise ConnectionError("nginx closed the connection")
        return data

    def makefile(self, *_):
        """What http.client reads an answer from."""
        return Reader(self)

    def ask(self, method, path, body=None):
        """As client.Line.ask. The key exchange of the connection is part of the answer."""
        text = json.dumps(body).encode() if body else b""
        head = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nContent-Length: {len(text)}\r\n\r\n"
        self._until(lambda: self.tls.write(head.encode() + text))
        answer = HTTPResponse(self, method=method)
        answer.begin()
        said = answer.read()
        if answer.status != 200:
            raise OSError(f"status {answer.status}: {said[:200].decode(errors='replace')}")
        return {**json.loads(said), "group": self.group}

    def close(self):
        self.socket.close()


class Reader:
    """Reads lines and bytes from a Line, as much as an answer needs."""

    def __init__(self, line):
        self.line, self.rest = line, b""

    def _more(self):
        self.rest += self.line._until(lambda: self.line.tls.read(65536))

    def readline(self, _limit=-1):
        while b"\n" not in self.rest:
            self._more()
        return self.read(self.rest.index(b"\n") + 1)

    def read(self, size):
        while len(self.rest) < size:
            self._more()
        part, self.rest = self.rest[:size], self.rest[size:]
        return part

    def flush(self):
        """HTTPResponse calls it when it is closed."""

    close = flush


class Customers(client.Client):
    """All customers of the site."""
    files = ("answers", "visits", "others")

    def line(self, place, who):
        """What opens a connection of this kind to this machine."""
        return lambda: Line(self.places[place], who)

    def until_all_answer(self):
        """Nothing to wait for: the test starts the customers only when the site answers."""

    def visit(self, who, place):
        """Visitors of one kind at one machine, one after the other."""
        while not self.stop.is_set():
            self.look(None, place, who)
            self.stop.wait(VISIT_PAUSE)

    def look(self, line, machine, who="new"):
        line, row = self.request(line, {"op": "visit", "m": machine, "who": who}, "GET", "/who", connect=self.line(machine, who))
        if line:
            line.close()
        self.write("others" if machine == "d" else "visits", row)
        return None, row

    def customers(self, ready):
        kinds = [who for who in ("old", "new") for _ in range(client.KEPT // 2)]
        return [*[(self.give, ready, who) for who in kinds],
                *[(self.visit, who, place) for who in ("old", "new") for place in ("a", "b")],
                (self.watch, "d")]

    def give(self, ready, who):
        """A kept customer of one kind."""
        self.keep(ready, self.line("a", who), who=who)

    def mark(self, words):
        """Notes this moment, and returns it."""
        now = time.monotonic_ns()
        self.write("visits", {"op": "mark", "name": words, "t0": now, "t1": now})
        return now


def main(folder, *addresses):
    """Runs the customers until `end`, or until the standard input is closed."""
    if ssl.OPENSSL_VERSION_INFO < (3, 5):
        sys.exit(f"refused: {ssl.OPENSSL_VERSION} cannot play a new customer, it needs 3.5")
    site = Customers(folder, dict(zip("abd", addresses, strict=True)))
    site.start()
    print("ready", flush=True)
    for text in sys.stdin:
        word, _, words = text.strip().partition(" ")
        if word == "end":
            break
        print(site.mark(words), flush=True)
    return 0 if site.end(site.line("a", "new")) else 1


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__[__doc__.index("usage:"):])
    sys.exit(main(*sys.argv[1:]))
