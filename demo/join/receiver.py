"""The receiver of the teleportation. It holds the third qubit (simulated). Two
measured bits arrive through nginx, and it corrects the qubit with them. Then it
undoes the state that the sender made and measures: the result must be 0.

usage: receiver.py right|wrong     wrong leaves out the second bit's correction
"""

import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

from qpu import Qpu

# How nginx names X25519MLKEM768: by its number when its OpenSSL has no name for it.
SAFE = {"X25519MLKEM768", "0x11ec"}


class Receiver(BaseHTTPRequestHandler):
    """Answers /bits/AB, where A and B are the two bits. nginx adds the key exchange."""

    def do_GET(self):
        bits = re.fullmatch(r"/bits/([01])([01])", self.path)
        if not bits:
            self.send_error(404)
            return
        used = self.headers.get("Key-Exchange", "nothing")
        if used not in SAFE:
            # No verdict: the world stays unknown, and the sender says why.
            self.send_error(403, f"the bits came by {used}")
            return
        first, second = bits.groups()
        qpu = Qpu()
        if second == "1" and sys.argv[1] == "right":
            qpu.gate("X", 2)
        if first == "1":
            qpu.gate("Z", 2)
        for gate in "ZSTH":  # Z S T is T backwards, and H undoes H
            qpu.gate(gate, 2)
        last = qpu.measure(2)
        qpu.verdict(last == 0, f"bits {first}{second} by {used}, then {last}")
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8080), Receiver).serve_forever()
