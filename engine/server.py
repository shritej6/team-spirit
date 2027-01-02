"""Hears the questions of the quantum devices (simulated) on a Unix socket.

Each machine has one device. It opens a connection for each question, and waits for the
reply, which comes from the conductor. No reply means that the device asks again. The
form of the messages is in docs/INTERFACES.md, section 2.
"""

from __future__ import annotations

import errno
import json
import logging
import socket
import socketserver
import struct
import threading
import traceback
from pathlib import Path

from .cluster import ClusterError
from .conductor import Conductor, Refused
from .limits import QUESTION_BYTES
from .records import Unusable

log = logging.getLogger("engine")
LONGEST = 200  # letters of what a guest said that go into the log
SOCKET = Path("/run/virtax-quantum/engine.sock")


def receive(stream: socket.socket) -> dict[str, object]:
    """Reads one message: its length in 4 bytes, then a JSON object. Raises `ValueError` for
    anything else. The length is checked before the text is read into memory."""
    (length,) = struct.unpack("<I", _exactly(stream, 4))
    if length > QUESTION_BYTES:
        raise ValueError(f"a message of {length} bytes is too long")
    message = json.loads(_exactly(stream, length))
    if not isinstance(message, dict):
        raise ValueError("a message is not an object")
    return message


def _question(stream: socket.socket) -> tuple[str, int, dict[str, object]]:
    """The machine, the number and the whole question. `ValueError` when one is missing."""
    question = receive(stream)
    machine, seq = question.get("machine"), question.get("seq")
    if not isinstance(machine, str) or not isinstance(seq, int):
        raise ValueError("a question names no machine or no number")
    return machine, seq, question


def _exactly(stream: socket.socket, count: int) -> bytes:
    """Reads `count` bytes. One `recv` can give fewer than were asked for."""
    data = b""
    while len(data) < count:
        more = stream.recv(count - len(data))
        if not more:
            raise ConnectionError("the device hung up")
        data += more
    return data


def send(stream: socket.socket, message: dict[str, object]) -> None:
    """Writes one message in the same form as `receive` reads it."""
    data = json.dumps(message).encode()
    stream.sendall(struct.pack("<I", len(data)) + data)


class _Handler(socketserver.BaseRequestHandler):
    """Answers one connection, in a thread of its own."""

    server: Server

    def handle(self) -> None:
        try:
            try:
                asked = _question(self.request)
            except ValueError as error:
                self.server.complain("", "a question is not one", str(error))
                return
            self._answer(*asked)
        except (ConnectionError, TimeoutError):
            # The usual end while a machine is saved: its device hangs up and
            # asks again once the machine goes on.
            log.debug("a device hung up")
        except ClusterError as error:
            # Without a reply the device asks again. If this never works, the world
            # runs out of time and stays unknown.
            log.warning("a machine was not saved, its device asks again: %s", error)

    def _answer(self, machine: str, seq: int, question: dict[str, object]) -> None:
        """Sends the answer, or the error of a refused question. Sends nothing when the
        device must ask again, or when the engine itself failed."""
        try:
            value = self.server.conductor.answer(machine, seq, question)
        except Refused as refused:
            self.server.complain(machine, f"refused {machine}'s question {seq}", str(refused))
            send(self.request, {"seq": seq, "error": str(refused)})
            return
        except ClusterError:
            raise
        except Exception as error:  # noqa: BLE001 - it is in the log, and the world stays unknown
            where = "".join(traceback.format_tb(error.__traceback__))
            self.server.complain(f"engine for {machine}", f"{where}the engine failed at {machine}'s"
                                 f" question {seq}", f"{type(error).__name__}: {error}", logging.ERROR)
            return
        if value is not None:
            send(self.request, {"seq": seq, "value": value})


def remove_stale(path: Path) -> None:
    """Removes the socket file that a killed engine left. To find out, it connects: when
    another engine answers there, the file stays."""
    try:
        with socket.socket(socket.AF_UNIX) as stream:
            stream.connect(str(path))
    except FileNotFoundError:
        return
    except ConnectionRefusedError:
        path.unlink(missing_ok=True)
    except PermissionError:
        log.warning("%s may be left: only root can tell", path)


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """The engine's end of the socket. Use it in `with`: it hears until the block ends."""

    daemon_threads = True  # a device that waits must not keep the engine from its end
    request_queue_size = 128  # many copies can connect at once, and Python would queue only 5

    def __init__(self, path: Path, conductor: Conductor) -> None:
        remove_stale(path)
        try:
            super().__init__(str(path), _Handler)
        except OSError as error:
            if error.errno != errno.EADDRINUSE:
                raise
            raise Unusable(f"another engine hears at {path}: wait until it ends, or stop it") from error
        self.conductor = conductor
        self._path = path
        self._complained: set[str] = set()

    def complain(self, machine: str, what: str, why: str, level: int = logging.WARNING) -> None:
        """Logs only the first fault of each machine, because a broken guest can ask wrongly
        for ever. The text can come from the guest, so it is cut, and `ascii` keeps it in
        one line without control characters."""
        first = machine not in self._complained
        self._complained.add(machine)
        log.log(level if first else logging.DEBUG,
                "%s: %s", what, ascii(why)[1:-1][:LONGEST])

    def __enter__(self) -> "Server":
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        self.shutdown()
        self.server_close()
        remove_stale(self._path)  # only if it is stale: another engine can hear there by now
