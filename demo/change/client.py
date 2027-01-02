"""The customers of a site of two machines. They write down every answer, and judge nothing:
checker/whole.py and demo/change/shield/mix.py read what they wrote.

Old customers know only today's key exchange. New ones also offer the quantum-safe one, and
get it from a machine that was upgraded. So the log shows each machine as the outside sees it.
- KEPT connections of each kind are opened once and give orders to `a` until the end.
- Visitors of each kind come to each machine all the time, each on a connection of its own.

They write two files, FOLDER/answers.jsonl for what asked both machines and FOLDER/visits.jsonl
for the rest. Each line is one request, written before the next one of that customer goes out:
  c        number of the connection. A new connection always has a new number
  n        number of the request, never used twice
  op       in the answers: "add" an order through both machines, or "all", the last look.
           In the visits: "visit" one machine, `at`, or "mark", a moment that the test named in `err`
  t0, t1   when it was sent and when its answer was there or it gave up, in ns of this clock
  ok, err  whether it got a right answer, and why not
  va, vb   the version of each machine, 1 is old and 2 is new. null: this request did not ask it
  life, seq, life_b, seq_b    which life of the book in each machine answered, and its how manieth
  who, kept, group    "old" or "new" customer, whether the connection is a kept one, and the
           key exchange that this connection got, as read from the first message of nginx

usage: client.py FOLDER A_HOST:PORT B_HOST:PORT [D_HOST:PORT]      D: a machine that nobody may change
It is steered by lines on its standard input, and answers each on its standard output:
  mark WORDS   notes the moment in the visits, and prints it in ns
  end          stops the customers, makes the last look ("all": the orders of each machine), ends
"""
import itertools
import json
import socket
import ssl
import sys
import threading
import time
from http.client import HTTPException, HTTPResponse
from pathlib import Path

HERE = Path(__file__).resolve().parent
# In this repository the shield is two folders up. In a machine all is in /opt.
sys.path[:0] = [str(HERE.parent / "shield"), str(HERE.parents[1] / "shield")]
import probe  # noqa: E402

KEPT = 4                                  # connections of each kind that stay open
PAUSE, VISIT_PAUSE = 0.1, 0.05            # seconds between two requests of one customer, and between two visitors
PATIENCE = 120                            # seconds: a machine that is held answers late, and is not lost
LOST = (OSError, HTTPException, ValueError, KeyError, IndexError, probe.NoAnswer)
EMPTY = dict.fromkeys(("va", "vb", "life", "seq", "life_b", "seq_b", "group"))


class Connection:
    """One TLS connection. It reads the key exchange from nginx's first message itself, because
    Python has no call for that before 3.15."""

    def __init__(self, address, who):
        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE  # a test certificate
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        if who == "old":
            context.set_ecdh_curve("X25519")
        self.socket = socket.create_connection(address, PATIENCE)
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
                if self.group is None:    # the first message of nginx says which group it picked
                    head = probe._read(self.socket, 5)
                    data = head + probe._read(self.socket, int.from_bytes(head[3:], "big"))
                    self.group = probe.parse_hello(data[5:])[0] if head[0] == 22 else "refused"
                else:
                    data = self.socket.recv(65536)
                    if not data:
                        raise ConnectionError("nginx closed the connection") from None
                self.come.write(data)

    def makefile(self, *_):
        """What http.client reads an answer from."""
        return Reader(self)

    def ask(self, method, path, body=b""):
        """One request. Returns the answer as a dictionary, or raises one of LOST."""
        text = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body
        self._until(lambda: self.tls.write(text))
        answer = HTTPResponse(self, method=method)
        answer.begin()
        content = answer.read()
        if answer.status != 200:
            raise OSError(f"status {answer.status}: {content[:300].decode(errors='replace')}")
        return json.loads(content)

    def close(self):
        self.socket.close()


class Reader:
    """Reads lines and bytes from a Connection, as much as an answer needs."""

    def __init__(self, connection):
        self.connection, self.rest = connection, b""

    def _more(self):
        self.rest += self.connection._until(lambda: self.connection.tls.read(65536))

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


class Log:
    """The two files. Each line is complete in its file before the call returns."""

    def __init__(self, folder):
        self.answers, self.visits = (open(Path(folder, f"{name}.jsonl"), "x", buffering=1) for name in ("answers", "visits"))
        self.lock = threading.Lock()
        self.connections, self.requests = itertools.count(1), itertools.count(1)

    def write(self, **facts):
        text = json.dumps(facts) + "\n"
        with self.lock:
            (self.answers if facts["op"] in ("add", "all") else self.visits).write(text)


class Customers:
    """All customers of one site. `places` has the address of each machine, by its name."""

    def __init__(self, log, places):
        self.log, self.places, self.ending, self.threads = log, places, threading.Event(), []

    def request(self, line, what, op, place):
        """Makes one request and writes its line. `what` says who asks. Returns whether it got an answer."""
        number, begun = next(self.log.requests), time.time_ns()
        facts = {**what, "n": number, "op": op, "t0": begun, **EMPTY}
        try:
            line = line or Connection(self.places[place], what["who"])
            facts["group"] = line.group
            path, body = {"add": ("/add", json.dumps({"n": number}).encode()), "all": ("/all", b"")}.get(op, ("/version", b""))
            reply = line.ask("POST" if body else "GET", path, body)
            facts.update(self.named(reply, op, place), ok=True, err=None)
        except LOST as error:
            facts.update(ok=False, err=f"{type(error).__name__} {error}")
        facts["t1"] = time.time_ns()
        if op == "all" and "d" in self.places:
            facts["vd"] = self.untouched()
        self.log.write(**facts)
        if not what["kept"] and line:
            line.close()
        return facts["ok"]

    @staticmethod
    def named(reply, op, place):
        """The facts of an answer. A machine that was visited speaks of itself: in the line it has its own name."""
        if op == "visit":
            end = "" if place == "a" else f"_{place}"
            return {"at": place, f"v{place}": reply["va"], f"life{end}": reply["life"], f"seq{end}": reply["seq"]}
        names = ("va", "vb", "life", "seq", "life_b", "seq_b", *(("a", "b") if op == "all" else ()))
        return {name: reply[name] for name in names}

    def untouched(self):
        """The version of machine d, or None when it does not answer."""
        try:
            line = Connection(self.places["d"], "new")
            try:
                return line.ask("GET", "/version")["va"]
            finally:
                line.close()
        except LOST:
            return None

    def keep(self, who, line):
        """A customer with one connection, which is never replaced: when it is lost, that is the end."""
        what = {"c": next(self.log.connections), "who": who, "kept": True}
        while not self.ending.is_set() and self.request(line, what, "add", "a"):
            self.ending.wait(PAUSE)
        line.close()

    def visit(self, who, place):
        """New visitors of one kind at one machine, one after the other."""
        while not self.ending.is_set():
            self.request(None, {"c": next(self.log.connections), "who": who, "kept": False}, "visit", place)
            self.ending.wait(VISIT_PAUSE)

    def start(self):
        """Opens the kept connections, and then lets everyone begin."""
        kept = [(self.keep, (who, Connection(self.places["a"], who))) for who in ("old", "new") for _ in range(KEPT)]
        visits = [(self.visit, (who, place)) for who in ("old", "new") for place in ("a", "b")]
        self.threads = [threading.Thread(target=work, args=words, daemon=True) for work, words in kept + visits]
        for thread in self.threads:
            thread.start()

    def end(self):
        """Lets each customer finish its request. Then, when no order is under way, the last look."""
        self.ending.set()
        for thread in self.threads:
            thread.join()
        return self.request(None, {"c": next(self.log.connections), "who": "new", "kept": False}, "all", "a")


def main(folder, *places):
    """Runs the customers until `end`, or until the standard input is closed."""
    if ssl.OPENSSL_VERSION_INFO < (3, 5):
        sys.exit(f"refused: {ssl.OPENSSL_VERSION} cannot play a new customer, it needs 3.5")
    log = Log(folder)
    site = Customers(log, {name: (place.rpartition(":")[0], int(place.rpartition(":")[2]))
                           for name, place in zip("abd", places)})
    site.start()
    print("ready", flush=True)
    for line in sys.stdin:
        word, _, words = line.strip().partition(" ")
        if word == "end":
            break
        now = time.time_ns()
        log.write(c=0, n=next(log.requests), op="mark", t0=now, t1=now, ok=True, err=words)
        print(now, flush=True)
    return 0 if site.end() else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
