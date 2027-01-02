"""The shop's payment service: a process of its own, with its database on disk.

It takes an order number over TCP, takes the money, and answers "paid". Three
things can go wrong, and the quantum device says whether they do: the request
is lost, the service is killed after it took the money, the answer is lost.
usage: shop.py PORT DATABASE before|usual|now
"""

import os
import signal
import socket
import sqlite3
import sys

from qpu import Qpu


def happens(device, what):
    """Asks the device whether this fault happens now."""
    return bool(device.draw(what))


def open_database(path):
    """FULL: a payment is on the disk before the service goes on."""
    database = sqlite3.connect(path)
    database.execute("PRAGMA synchronous = FULL")
    database.execute("CREATE TABLE IF NOT EXISTS payments (receipt TEXT, cents INTEGER)")
    return database


def take_money(database, order, how):
    """`before` takes what it is asked for. The fix takes an order's money once."""
    with database:
        database.execute("BEGIN IMMEDIATE")
        known = database.execute("SELECT 1 FROM payments WHERE receipt = ?", (order,)).fetchone()
        if how == "before" or not known:
            database.execute("INSERT INTO payments VALUES (?, 1999)", (order,))


def serve(port, path, how):
    """Serves one customer after the other, until the service is killed."""
    device, database = Qpu(), open_database(path)
    with socket.create_server(("127.0.0.1", port)) as shop:
        while True:
            line, _ = shop.accept()
            with line:
                order = line.recv(100).decode()
                if not order or happens(device, "request_lost"):
                    continue                       # closed: the customer hears nothing
                take_money(database, order, how)
                if happens(device, "killed"):
                    shop.close()                   # else the next try can be lost in this dying process
                    os.kill(os.getpid(), signal.SIGKILL)
                if not happens(device, "answer_lost"):
                    line.sendall(b"paid")


if __name__ == "__main__":
    serve(int(sys.argv[1]), sys.argv[2], sys.argv[3])
