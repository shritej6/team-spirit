"""The customers outside a change, in the tests of `vx change`. They write down every answer
and judge nothing: checker/whole.py does, from what they wrote.

usage: client.py FOLDER A C D       (each is ADDRESS:PORT of one machine)
- Eight KEPT connections give orders to machine a all the time. Each is opened once. Only when
  one is lost does another take its place, with another number.
- A newcomer gives one order on a connection of its own, every 0.3 seconds.
- One connection each asks c and d who they are: nobody may hold or change d.
It makes FOLDER/ready when each kept connection has had two answers. When FOLDER/stop is
there, nobody gives another order. It waits for the answers that are due, then asks for all
orders once, and ends. Exit code 0: it got that last answer.

FOLDER/answers.jsonl has a line for each request to a, written before the next request on that
connection goes out:
  c        number of the connection. A new connection always has a new number
  n        number of the order, never used twice
  op       "add" an order, or "all", the last look
  t0, t1   when it was sent, and when its answer was there or it gave up: time.monotonic_ns()
           of this computer. The time of day can be set back during a test, and then an old
           answer after a new one would not be seen
  ok, err  whether it got a right answer, and why not
and what book.py answered: va, vb, life, seq, life_b and seq_b. The last look also has the
orders a and b of each machine, and vc and vd, the versions of c and d.
FOLDER/others.jsonl has the same for c and d, with the name of the machine as `m`.
"""
import http.client
import itertools
import json
import sys
import threading
import time
from pathlib import Path

KEPT, PAUSE, NEW_PAUSE = 8, 0.05, 0.3     # connections, and seconds between two requests
PATIENCE = 120                            # seconds: a machine that is held answers late, and is not lost
STARTING = 60                             # seconds until all machines must answer
LOST = (OSError, http.client.HTTPException, ValueError, KeyError)


class Line:
    """One connection. It is never opened again by itself: that would hide a loss."""

    def __init__(self, address):
        host, _, port = address.rpartition(":")
        self.http = http.client.HTTPConnection(host, int(port), timeout=PATIENCE)
        self.http.connect()
        self.http.auto_open = 0

    def ask(self, method, path, body=None):
        """The answer to one request. Raises one of LOST when there was no right one."""
        self.http.request(method, path, json.dumps(body) if body else None)
        answer = self.http.getresponse()
        text = answer.read()
        if answer.status != 200:
            raise OSError(f"status {answer.status}: {text[:200].decode(errors='replace')}")
        return json.loads(text)

    def close(self):
        self.http.close()


class Client:
    """All customers. `places` has the address of each machine that they reach, by its name."""
    files = ("answers", "others")

    def __init__(self, folder, places):
        self.folder, self.places = Path(folder), places
        self.notes = {name: open(self.folder / f"{name}.jsonl", "x", buffering=1, encoding="utf-8") for name in self.files}
        self.lock, self.stop, self.threads = threading.Lock(), threading.Event(), []
        self.connections, self.orders = itertools.count(1), itertools.count(1)

    def write(self, name, row):
        text = json.dumps(row) + "\n"
        with self.lock:
            self.notes[name].write(text)

    def request(self, line, what, method, path, body=None, connect=None):
        """One request and its row, which is not written yet. `connect` makes the line, when there
        is none. Returns both. The line is None when it was lost."""
        row = {**what, "t0": time.monotonic_ns()}
        try:
            line = line or connect()
            row |= {**line.ask(method, path, body), "ok": True, "err": None}
        except LOST as error:
            row |= {"ok": False, "err": f"{type(error).__name__} {error}"}
            if line:
                line.close()
            line = None
        return line, row | {"t1": time.monotonic_ns()}

    def order(self, line, number, connect, **what):
        """Gives one order to a. Returns the line, None when it was lost."""
        order = next(self.orders)
        line, row = self.request(line, {"c": number, "n": order, "op": "add", **what}, "POST", "/add", {"n": order}, connect)
        self.write("answers", row)
        return line

    def keep(self, ready, connect, **what):
        """A customer whose connection stays open."""
        line, number, answers = None, 0, 0
        while not self.stop.is_set():
            number = number if line else next(self.connections)
            line = self.order(line, number, connect, **what)
            answers += line is not None
            if line and answers == 2:
                ready.release()
            self.stop.wait(PAUSE)
        if line:
            line.close()

    def newcomers(self):
        """New customers, one after the other."""
        while not self.stop.wait(NEW_PAUSE):
            line = self.order(None, next(self.connections), lambda: Line(self.places["a"]))
            if line:
                line.close()

    def look(self, line, machine):
        """Asks a machine who it is. Returns the line and the row, which is written."""
        line, row = self.request(line, {"m": machine}, "GET", "/who", connect=lambda: Line(self.places[machine]))
        self.write("others", row)
        return line, row

    def watch(self, machine):
        line = None
        while not self.stop.is_set():
            line, _ = self.look(line, machine)
            self.stop.wait(PAUSE)
        if line:
            line.close()

    def until_all_answer(self):
        """Waits until each machine has started. Nothing of this is written down."""
        until = time.monotonic() + STARTING
        for name, address in self.places.items():
            while True:
                try:
                    line = Line(address)
                    line.ask("GET", "/all" if name == "a" else "/who")
                    line.close()
                    break
                except LOST:
                    if time.monotonic() > until:
                        raise
                    time.sleep(0.1)

    def customers(self, ready):
        """Each customer: what it does, with its words."""
        return [*[(self.keep, ready, lambda: Line(self.places["a"]))] * KEPT, (self.newcomers,),
                (self.watch, "c"), (self.watch, "d")]

    def start(self):
        """Lets everyone begin, and waits until each kept connection is in use."""
        self.until_all_answer()
        ready = threading.Semaphore(0)
        for work, *words in self.customers(ready):
            self.threads.append(threading.Thread(target=work, args=words, daemon=True))
            self.threads[-1].start()
        for _ in range(KEPT):
            ready.acquire()

    def end(self, connect=None):
        """Waits for the answers that are due, and takes the last look. Whether it got it."""
        self.stop.set()
        for thread in self.threads:
            thread.join()
        others = {f"v{name}": self.look(None, name)[1].get("v") for name in self.places if name in "cd"}
        _, row = self.request(None, {"c": next(self.connections), "n": None, "op": "all"}, "GET", "/all",
                              connect=connect or (lambda: Line(self.places["a"])))
        self.write("answers", row | (others if row["ok"] else {}))
        return row["ok"]


def main(folder, *addresses):
    client = Client(folder, dict(zip("acd", addresses, strict=True)))
    client.start()
    (client.folder / "ready").touch()
    while not (client.folder / "stop").exists():
        time.sleep(0.02)
    return 0 if client.end() else 1


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__[__doc__.index("usage:"):])
    sys.exit(main(*sys.argv[1:]))
