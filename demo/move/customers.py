"""The customers of the nginx that is moved. They are in a machine of their own, so
every request crosses the network between the two.

KEPT connections are opened once, before the upgrade, and never again. Each asks for
the page ten times a second. One more thread plays new customers, one after the other.

usage: customers.py HOST
The host of this test writes /run/move/mark ("NAME", or "NAME all") and gets
/run/move/window-NAME: what the customers saw since the mark before. With `all` the
answer waits until every kept connection has had an answer to a request that it sent
after the mark, and a new customer was served. So it is known that each of them works now.
"""
import json
import socket
import ssl
import sys
import threading
import time
from http.client import HTTPException
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shield"))
import probe  # noqa: E402
import trial  # noqa: E402

NOTES = Path("/run/move")
KEPT, PAUSE, NEW_PAUSE = 12, 0.1, 0.3
PATIENCE = 120                            # seconds: a held nginx answers late, and that is not "cut off"
LOST = (OSError, HTTPException, probe.NoAnswer)


class Customer(trial.Client):
    """One TLS connection that stays open and is never replaced, with more patience."""

    def __init__(self, address):          # not that of trial.Client: it waits 5 s at most
        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE  # a test certificate
        self.socket = context.wrap_socket(socket.create_connection(address, PATIENCE), server_hostname="localhost")


class Seen:
    """What the customers saw since the last mark. Shared by all threads."""

    def __init__(self, page):
        self.page, self.lock = page, threading.Lock()
        self.lost = []                    # every customer that was lost, in words, for ever
        self.clear()

    def clear(self):
        self.answers = self.new = self.wrong = 0
        self.longest = self.longest_new = 0.0
        self.groups = {}

    def kept(self, seconds, page):
        """An old customer got an answer after so many seconds."""
        with self.lock:
            self.answers += 1
            self.wrong += page != self.page
            self.longest = max(self.longest, seconds)

    def came(self, seconds, page, group):
        """A new customer was served."""
        with self.lock:
            self.new += 1
            self.wrong += page != self.page
            self.longest_new = max(self.longest_new, seconds)
            self.groups[group] = self.groups.get(group, 0) + 1

    def gone(self, words):
        with self.lock:
            self.lost.append(words)


class Kept(threading.Thread):
    """An old customer, from before the upgrade."""

    def __init__(self, number, address, seen):
        super().__init__(daemon=True)
        self.number, self.seen, self.client = number, seen, Customer(address)
        self.client.fetch()
        self.sent, self.answered = 0.0, 0.0     # when the last request went out, and that of the last answer

    def run(self):
        while True:
            self.sent = sent = time.monotonic()
            try:
                page = self.client.fetch()
            except LOST as error:
                self.seen.gone(f"old customer {self.number}: {type(error).__name__} {error}")
                return
            self.seen.kept(time.monotonic() - sent, page)
            self.answered = sent
            time.sleep(PAUSE)

    def waits(self):
        """Seconds that it has waited for the answer that is due now."""
        return time.monotonic() - self.sent if self.sent > self.answered else 0.0


def newcomers(address, seen):
    """New customers, one after the other: which key exchange each gets, and its page."""
    while True:
        begun = time.monotonic()
        try:
            group = probe.ask(address, list(probe.GROUPS), [probe.NEW, "X25519"], timeout=PATIENCE)[0]
            client = Customer(address)
            with client.socket:
                seen.came(time.monotonic() - begun, client.fetch(), group)
        except LOST as error:
            seen.gone(f"a new customer: {type(error).__name__} {error}")
        time.sleep(NEW_PAUSE)


def window(name, every, kept, seen):
    """Writes down what was seen since the last mark, and begins anew."""
    asked = time.monotonic()
    while every and time.monotonic() - asked < PATIENCE:
        if (seen.new or seen.lost) and all(one.answered >= asked or not one.is_alive() for one in kept):
            break
        time.sleep(0.01)
    with seen.lock:
        value = {"alive": sum(one.is_alive() for one in kept), "kept": len(kept), "answers": seen.answers,
                 "answered_since": sum(one.answered >= asked for one in kept) if every else None,
                 "longest_s": round(max(seen.longest, *(one.waits() for one in kept)), 3),
                 "new": seen.new, "longest_new_s": round(seen.longest_new, 3), "groups": seen.groups,
                 "wrong_pages": seen.wrong, "lost": list(seen.lost)}
        seen.clear()
    (NOTES / "new").write_text(json.dumps(value) + "\n")
    (NOTES / "new").rename(NOTES / f"window-{name}")


def main(host):
    address = (host, 443)
    until = time.monotonic() + 60
    while True:                           # the other machine may still be starting
        try:
            page = Customer(address).fetch()
            break
        except LOST:
            if time.monotonic() > until:
                raise
            time.sleep(0.2)
    seen = Seen(page)
    kept = [Kept(number, address, seen) for number in range(KEPT)]
    for one in kept:
        one.start()
    threading.Thread(target=newcomers, args=(address, seen), daemon=True).start()
    (NOTES / "ready").write_text("{}\n")
    while True:
        try:
            name, *every = (NOTES / "mark").read_text().split()
        except FileNotFoundError:
            time.sleep(0.01)
            continue
        (NOTES / "mark").unlink()
        window(name, bool(every), kept, seen)


if __name__ == "__main__":
    NOTES.mkdir(exist_ok=True)
    main(*sys.argv[1:])
