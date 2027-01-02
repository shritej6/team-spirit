"""A small client outside the change. Only good enough to test the trials: the real one is
demo/change/client.py. It writes down what it sees, and never says if that is right.

usage: small_client.py OUT A C D       (each is ADDRESS:PORT of one machine)
Writes OUT/answers.jsonl and OUT/others.jsonl, as demo/change/record.py says. Makes
OUT/ready when each connection has had two answers. When OUT/stop is there it sends no new
add, waits for the answers that are due, reads all once, and ends with 0.
"""
import http.client
import itertools
import json
import sys
import threading
import time
from pathlib import Path

KEPT, PAUSE, NEW_PAUSE, PATIENCE = 8, 0.02, 0.3, 120
LOST = (OSError, http.client.HTTPException, ValueError)


class Client:
    def __init__(self, out, addresses):
        self.out, self.addresses = Path(out), addresses
        self.files = {name: open(self.out / f"{name}.jsonl", "a", buffering=1, encoding="utf-8")
                      for name in ("answers", "others")}
        self.lock, self.connections, self.numbers = threading.Lock(), itertools.count(1), itertools.count(1)
        self.stop = threading.Event()

    def connect(self, machine):
        host, port = self.addresses[machine].split(":")
        with self.lock:
            return next(self.connections), http.client.HTTPConnection(host, int(port), timeout=PATIENCE)

    def write(self, name, row):
        """The line is in the file before the next request of this connection goes out."""
        with self.lock:
            self.files[name].write(json.dumps(row) + "\n")

    def ask(self, connection, op, number=None):
        """One request to machine a. Returns the line for the record, which is not written yet."""
        name, line = connection
        row = {"c": name, "n": number, "op": op, "t0": time.monotonic_ns()}
        try:
            line.request(*(("GET", "/all") if op == "all" else ("POST", "/add", json.dumps({"n": number}))))
            answer = line.getresponse()
            said = json.loads(answer.read())
            if answer.status != 200:
                raise OSError(f"status {answer.status}")
            row |= {"ok": True, **said, "err": None}
        except LOST as error:
            row |= {"ok": False, "err": f"{type(error).__name__} {error}"}
        return row | {"t1": time.monotonic_ns()}

    def add(self, connection):
        with self.lock:
            number = next(self.numbers)
        row = self.ask(connection, "add", number)
        self.write("answers", row)
        return row["ok"]

    def kept(self, ready):
        """One connection that is never replaced while it lives. A lost one gets a new number."""
        connection, answers = self.connect("a"), 0
        while not self.stop.is_set():
            if self.add(connection):
                answers += 1
                if answers == 2:
                    ready.release()
            else:
                connection[1].close()
                connection = self.connect("a")
            time.sleep(PAUSE)

    def newcomers(self):
        while not self.stop.wait(NEW_PAUSE):
            connection = self.connect("a")
            self.add(connection)
            connection[1].close()

    def other(self, machine):
        """Asks c or d who it is, again and again: d must answer all the time."""
        connection = self.connect(machine)
        while not self.stop.is_set():
            self.look(machine, connection)
            time.sleep(0.05)

    def look(self, machine, connection):
        row = {"m": machine, "t0": time.monotonic_ns()}
        try:
            connection[1].request("GET", "/who")
            row |= {"ok": True, **json.loads(connection[1].getresponse().read())}
        except LOST as error:
            connection[1].close()           # http.client opens it again for the next request
            row |= {"ok": False, "err": f"{type(error).__name__} {error}"}
        self.write("others", row | {"t1": time.monotonic_ns()})
        return row

    def run(self):
        ready = threading.Semaphore(0)
        threads = [threading.Thread(target=self.kept, args=(ready,), daemon=True) for _ in range(KEPT)]
        threads += [threading.Thread(target=self.newcomers, daemon=True)]
        threads += [threading.Thread(target=self.other, args=(machine,), daemon=True) for machine in "cd"]
        for thread in threads:
            thread.start()
        for _ in range(KEPT):
            ready.acquire()
        (self.out / "ready").touch()
        while not (self.out / "stop").exists():
            time.sleep(0.02)
        self.stop.set()
        for thread in threads:
            thread.join()
        others = {machine: self.look(machine, self.connect(machine)) for machine in "cd"}
        last = self.ask(self.connect("a"), "all")
        if last["ok"]:
            last |= {f"v{machine}": row.get("v") for machine, row in others.items()}
        self.write("answers", last)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__[__doc__.index("usage:"):])
    Client(sys.argv[1], dict(zip("acd", sys.argv[2:], strict=True))).run()
