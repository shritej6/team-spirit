"""The order book of demo/change/book.py behind the nginx of its machine. The change is not
in the book here but in nginx: the quantum-safe key exchange. So the version is what nginx
itself does with a new customer, and nobody has to be believed.

usage: behind.py NAME [HOST:PORT]      the nginx of machine b, for machine a only
       behind.py orders                prints what a customer on this machine gets for GET /all
"""
import http.client
import json
import ssl
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# In this repository the shield is three folders up. In a machine all is in /opt.
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "shield"), str(HERE.parents[2] / "shield")]
import book  # noqa: E402
import probe  # noqa: E402

OLD, NEW = 1, 2
FILE, OWN = "/var/lib/orders", ("127.0.0.1", 443)


def version(address):
    """Which of the two versions the nginx at this address is now."""
    try:
        picked, _ = probe.ask(address, list(probe.GROUPS), [probe.NEW, "X25519"], timeout=book.PATIENCE)
    except probe.NoAnswer as error:
        raise OSError(f"nginx gave no answer: {error}") from error
    return NEW if picked == probe.NEW else OLD


class Next(book.Peer):
    """Machine b, over TLS and through its nginx."""

    def connect(self):
        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE  # a test certificate
        return http.client.HTTPSConnection(self.host, self.port, timeout=book.PATIENCE, context=context)


class SiteBook(book.Book):
    """The book of one machine of the site."""

    def version(self):
        return version(OWN)

    def pair(self, other):
        """Both versions at one moment. They are read one after the other, so this machine is
        asked again: if it changed in between, the pair was never true, and b is asked again."""
        mine = self.version()
        while True:
            theirs, again = self.peer.ask("GET", "/who"), self.version()
            if again == mine:
                return {**super().pair(other), "va": mine, "vb": theirs["v"]}
            mine = again


if __name__ == "__main__":
    name, *after = sys.argv[1:]
    if name == "orders":
        print(json.dumps(Next("localhost:443").ask("GET", "/all")))
        sys.exit()
    # Only nginx on the same machine can reach it.
    book.serve(SiteBook(name, FILE, Next(after[0]) if after else None), "127.0.0.1").serve_forever()
