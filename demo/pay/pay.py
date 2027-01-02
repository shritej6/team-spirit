"""Three customers pay in a shop whose network loses messages and whose payment
service can be killed. Is money taken twice, or taken and then denied?

usage: pay.py before|usual|now [FOLDER]   with FOLDER, on any free port
before: every request takes money. usual: the common fix, a receipt number, so
that a second request takes nothing. now: also, a customer who got no answer is
told "not known yet", and never "failed".
"""

import contextlib
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDERS, TRIES, PORT = 3, 3, 8000
STARTS_WITHIN = 20                        # seconds for the service to answer


class Shop:
    """Keeps the payment service running, as a system's supervisor does."""

    def __init__(self, folder, how, port=PORT):
        self.database, self.how, self.port = Path(folder) / "shop.db", how, port
        self.service = None

    def connect(self):
        """A connection to the service. Starts the service first if it does not run."""
        until = time.monotonic() + STARTS_WITHIN
        while True:
            if self.service is None or self.service.poll() is not None:
                self.service = subprocess.Popen(
                    [sys.executable, HERE / "shop.py", str(self.port), self.database, self.how])
            try:
                return socket.create_connection(("127.0.0.1", self.port))
            except ConnectionRefusedError:
                if time.monotonic() > until:
                    raise
                time.sleep(0.01)

    def pay(self, order):
        """Whether the shop answered that it is paid."""
        with self.connect() as line, contextlib.suppress(ConnectionError):
            line.sendall(order.encode())
            return line.recv(100) == b"paid"
        return False

    def taken(self, order):
        """How often the money of this order was taken, by the database."""
        with contextlib.closing(sqlite3.connect(self.database)) as database:
            return database.execute("SELECT count(*) FROM payments WHERE receipt = ?", (order,)).fetchone()[0]

    def close(self):
        if self.service:
            self.service.kill()
            self.service.wait()


def problem(order, told, taken):
    """What is wrong for this customer, in words, or nothing."""
    if taken > 1:
        return f"{order} was paid {taken} times"
    if told == "failed" and taken:
        return f"{order} was paid, but the customer was told that it failed"
    if told == "paid" and not taken:
        return f"{order} was not paid, but the customer was told that it was"
    return None


def buy(shop, how):
    """Every customer pays, and tries again when there is no answer. Returns what went
    wrong, in words."""
    wrong = []
    for number in range(1, ORDERS + 1):
        order = f"order {number}"
        answered = any(shop.pay(order) for _ in range(TRIES))
        told = "paid" if answered else "not known yet" if how == "now" else "failed"
        wrong.append(problem(order, told, shop.taken(order)))
        print(f"{order}: the customer was told: {told}. Payments in the database: {shop.taken(order)}.",
              file=sys.stderr, flush=True)
    return [found for found in wrong if found]


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as found:
        return found.getsockname()[1]


def main(how, folder=None):
    """Runs the shop once, and gives the verdict."""
    from qpu import Qpu
    device = Qpu()
    shop = Shop(tempfile.mkdtemp(prefix="shop-", dir=folder or "/var"), how, free_port() if folder else PORT)
    try:
        wrong = buy(shop, how)
        device.verdict(not wrong, "; ".join(wrong) or "every customer paid once, or knows what is open")
    finally:
        shop.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
