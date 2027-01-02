"""Makes an nginx busy by traffic alone, then runs one future of the killed
upgrade (demo/upgrade/mission.py) and takes the time of each part. The same
program runs as a plain process and in a copied machine.

usage: busy.py given STATE HOW COUNT INDEX   prints the verdict as JSON
       busy.py draw STATE HOW COUNT          asks /dev/qpu0 for the index
STATE is open-N, N customers who stay connected; or past-N, a few who stay and N
who have left, whose TLS sessions nginx keeps. COUNT futures are spread evenly
over the steps of the upgrade HOW, and INDEX is one of them, from 0.
"""
import json
import os
import resource
import socket
import ssl
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "nginx-start"))
import timed  # noqa: E402
from timed import mission  # noqa: E402

STAY, PAGES = 20, 10                      # customers in past-N; pages each open one has got
RETURNING = 8                             # who come back after the upgrade: in each state so many have left
FILES = 65536


def customers_of(state):
    """How many stay connected, and how many have left."""
    kind, _, number = state.partition("-")
    if kind not in ("open", "past") or not number.isdigit():
        raise ValueError(f"no state called {state!r}")
    return (int(number), 0) if kind == "open" else (STAY, int(number))


def spread(total, count):
    """`count` of the futures 0 to total - 1, evenly."""
    if not 0 < count <= total:
        raise ValueError(f"{count} of {total} futures")
    return [index * total // count for index in range(count)]


def tls():
    """One set of TLS settings for all customers. It checks no certificate."""
    context = ssl.create_default_context()
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE  # our own loopback
    return context


class Customer(mission.Client):
    """A customer as in demo/upgrade, but all share one context: reading the list of
    authorities again for each would be work of the customer and not of nginx."""
    context = tls()

    def __init__(self, address, session=None):
        self.socket = self.context.wrap_socket(
            socket.create_connection(address, 30), server_hostname="localhost", session=session)


class Busy(mission.Customers):
    """The customers of a busy server, some on every worker process."""

    def __init__(self, server, staying, gone):  # takes the place of the one above it
        self.address, self.master = mission.shield.tls_ports(server)[0][0], server.master
        first, self.old, self.ports = Customer(self.address), [], []
        with first.socket:
            self.page = first.fetch()
        self.before, self.after, self.newly = mission.Counter(), mission.Counter(), mission.Counter()
        self.served, self.sessions = 0, []
        idle = {worker: len(mission.sockets(worker)) for worker in server.processes()[1:]}
        for _ in range(max(gone, RETURNING)):
            self._come_and_go()
        for _ in range(staying):
            self._stay()
        self._on_every_worker(idle)

    def _page(self, client):
        """Asks for the page once. Ends with an error if it is another one."""
        if client.fetch() != self.page:
            raise SystemExit("nginx gave a wrong page before the upgrade")

    def _come_and_go(self):
        """A customer who gets one page and leaves. The first ones keep their TLS session."""
        client = Customer(self.address)
        with client.socket:
            self._page(client)
            if len(self.sessions) < RETURNING:
                self.sessions.append(client.socket.session)

    def _stay(self):
        """A customer who gets PAGES pages and stays connected."""
        client = Customer(self.address)
        for _ in range(PAGES):
            self._page(client)
        self.old.append(client)
        self.ports.append(client.socket.getsockname()[1])

    def _on_every_worker(self, idle):
        """A worker that holds nobody could be ended and no customer would notice.
        `idle` has the sockets that each had without customers."""
        most = len(self.old) + mission.MOST
        while min(len(mission.sockets(worker)) - own for worker, own in idle.items()) < mission.EACH:
            if len(self.old) >= most:
                raise SystemExit("nginx does not share its connections out")
            self._stay()

    def recognised(self):
        """How many returning customers nginx still knows, by their TLS session."""
        known = 0
        for session in self.sessions:
            try:
                client = Customer(self.address, session)
                with client.socket:
                    known += client.socket.session_reused and client.fetch() == self.page
            except mission.LOST:
                pass
        return known


def processor(pids):
    """Seconds of work of these processes until now."""
    ticks = os.sysconf("SC_CLK_TCK")
    rows = [Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split() for pid in pids]
    return round(sum(int(row[11]) + int(row[12]) for row in rows) / ticks, 2)


def prepare(state):
    """Starts nginx and brings it into this state by traffic. Returns its customers, its main
    process, and the seconds that each part took."""
    resource.setrlimit(resource.RLIMIT_NOFILE, (FILES, FILES))
    began = time.monotonic()
    master = timed.start_nginx()
    started = time.monotonic()
    server = mission.Server(master)
    customers = Busy(server, *customers_of(state))
    return customers, master, {
        "nginx": round(started - began, 4), "customers": round(time.monotonic() - started, 4),
        "nginx's own work": processor(server.processes())}


def finish(customers, master, ready, how, count, index):
    """Runs future `index` of `count` on the prepared nginx. Returns (passed, note, times)."""
    known = json.loads((HERE.parent / "upgrade" / f"steps-{how}").read_text())
    number = spread(len(known) + 1, count)[index]
    passed, note, times = timed.one(customers, master, known, number, how)
    note += f"; {customers.recognised()} of {len(customers.sessions)} returning customers recognised"
    return passed, note, {**ready, **times}


def main(what, state, how, count, index=None):
    """Prepares the state, then asks for the index or takes the given one. The question comes
    last, so that a copy has the whole preparation in it."""
    ready = prepare(state)
    if what == "given":
        passed, note, times = finish(*ready, how, int(count), int(index))
        print(json.dumps({"passed": passed, "note": note, "times": times}))
        return
    from qpu import Qpu                   # only in a machine with the device
    qpu = Qpu()
    (index,) = qpu.draw("kill")
    passed, note, times = finish(*ready, how, int(count), index)
    qpu.verdict(passed, timed.with_times(note, times))


if __name__ == "__main__":
    main(*sys.argv[1:])
