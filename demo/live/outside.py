"""Customers in a machine of their own. They do not stop when the server's machine
is saved, so they see how long it stands still. Inside that machine nobody can: its
clock stands still too.

Eight connections are asked for a page again and again, and never replaced. The
host writes the name of what goes on now to a file, and each request counts there.

usage: outside.py ADDRESS PORT DOOR
"""
import json
import socket
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "upgrade")]
import mission as upgrade  # noqa: E402

RUN = Path("/run/live")
CONNECTIONS, SLOW_MS = 8, 50


class Tally:
    """What the customers saw, for each thing that went on at the time."""

    def __init__(self):
        self._lock = threading.Lock()
        self._seen = defaultdict(lambda: {"answers": Counter(), "longest_ms": 0.0, "slow": 0})
        self.now = "before"

    def add(self, during, answer, seconds):
        """Counts one answer. `during` is what went on when the request began."""
        waited = round(seconds * 1000, 1)
        with self._lock:
            # A request that was under way at a change counts for both.
            for name in {during, self.now}:
                seen = self._seen[name]
                seen["answers"][answer] += 1
                seen["longest_ms"] = max(seen["longest_ms"], waited)
                seen["slow"] += waited > SLOW_MS

    def facts(self):
        with self._lock:
            return json.loads(json.dumps(self._seen))


def customer(client, page, tally):
    """Asks for the page again and again on one connection, until it is lost."""
    port = client.socket.getsockname()[1]
    while True:
        during, began = tally.now, time.monotonic()
        answer = upgrade.ask(client, page, port)
        tally.add(during, answer, time.monotonic() - began)
        if answer != upgrade.GOOD:
            return                        # it is never connected again
        time.sleep(0.002)


def door(port):
    """A port that any machine with a way to this one can reach."""
    with socket.create_server(("", port)) as server:
        while True:
            server.accept()[0].close()


def main(host, port, door_port):
    """Runs the door and the customers, and writes down what they saw, again and again."""
    threading.Thread(target=door, args=(int(door_port),), daemon=True).start()
    clients = [upgrade.Client((host, int(port))) for _ in range(CONNECTIONS)]
    page, tally = clients[0].fetch(), Tally()
    for client in clients:
        threading.Thread(target=customer, args=(client, page, tally), daemon=True).start()
    while True:
        if (RUN / "now").exists():
            tally.now = (RUN / "now").read_text().strip() or tally.now
        new = RUN / "outside.new"
        new.write_text(json.dumps({"connections": CONNECTIONS, "now": tally.now, "seen": tally.facts()}))
        new.rename(RUN / "outside")
        time.sleep(0.02)


if __name__ == "__main__":
    main(*sys.argv[1:])
