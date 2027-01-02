"""Teleports a qubit's state (simulated) to receiver.py. The two measured bits
travel through nginx, on a connection made after nginx was upgraded while it ran.

usage: sender.py NGINX_PID

In order: a connection with the old key exchange, the upgrade, a connection
that accepts X25519MLKEM768 only, then the measurements. So the machine is
copied with both connections open, and both must go on in every copy.
"""

import socket
import ssl
import subprocess
import sys
from http.client import HTTPResponse

from qpu import Qpu

sys.path.insert(0, "/opt/shield")
from probe import NEW, chosen  # noqa: E402

SERVER = ("127.0.0.1", 443)


class Connection:
    """One TLS connection that is never replaced. Without `group` it offers what
    client.cnf says, which is X25519MLKEM768 and nothing else."""

    def __init__(self, group=None):
        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE  # our own loopback
        if group:
            context.set_ecdh_curve(group)
        self._socket = context.wrap_socket(socket.create_connection(SERVER, 10))

    def get(self, path):
        """The body of the page. Ends the program when the answer is not 200."""
        self._socket.sendall(f"GET {path} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode())
        answer = HTTPResponse(self._socket)
        answer.begin()
        body = answer.read()
        if answer.status != 200:
            sys.exit(f"{path} was answered with {answer.status} {answer.reason}")
        return body


def upgrade(pid):
    """Runs the shield on nginx, and checks the key exchange before and after."""
    if chosen(SERVER) == NEW:
        sys.exit("nginx was quantum-safe before the upgrade")
    subprocess.run([sys.executable, "/opt/shield/shield.py", "apply", "--pid", pid], check=True)
    if chosen(SERVER) != NEW:
        sys.exit("nginx is not quantum-safe after the upgrade")


def main(pid):
    old = Connection("prime256v1")
    page = old.get("/")
    try:
        Connection()
    except ssl.SSLError:
        pass
    else:
        sys.exit("nginx took a quantum-safe connection before the upgrade")
    upgrade(pid)
    safe = Connection()

    qpu = Qpu()
    qpu.reset(3)
    qpu.gate("H", 0)
    qpu.gate("T", 0)  # the state to move
    qpu.gate("H", 1)
    qpu.gate("CX", 1, 2)  # the shared pair: qubit 2 is the receiver's
    qpu.gate("CX", 0, 1)
    qpu.gate("H", 0)
    first, second = qpu.measure(0), qpu.measure(1)
    if old.get("/") != page:
        sys.exit("the connection from before the upgrade gives another page")
    safe.get(f"/bits/{first}{second}")


if __name__ == "__main__":
    main(sys.argv[1])
