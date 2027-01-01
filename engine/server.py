"""Hears the questions of quantum devices, one on each connection."""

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
LONGEST = 200  # of what a guest said, in the log
SOCKET = Path("/run/virtax-quantum/engine.sock")


def receive(stream: socket.socket) -> dict[str, object]:
    """One message: a JSON object after its length."""
    (length,) = struct.unpack("<I", _exactly(stream, 4))
    if length > QUESTION_BYTES:
        raise ValueError(f"a message of {length} bytes is too long")
    message = json.loads(_exactly(stream, length))
    if not isinstance(message, dict):
        raise ValueError("a message is not an object")
    return message


def _question(stream: socket.socket) -> tuple[str, int, dict[str, object]]:
    question = receive(stream)
    machine, seq = question.get("machine"), question.get("seq")
    if not isinstance(machine, str) or not isinstance(seq, int):
        raise ValueError("a question names no machine or no number")
    return machine, seq, question


def _exactly(stream: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        more = stream.recv(count - len(data))
        if not more:
            raise ConnectionError("the device hung up")
        data += more
    return data


def send(stream: socket.socket, message: dict[str, object]) -> None:
    data = json.dumps(message).encode()
    stream.sendall(struct.pack("<I", len(data)) + data)


class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        conductor: Conductor = self.server.conductor  # type: ignore[attr-defined]
        try:
            try:
                asked = _question(self.request)
            except ValueError as error:
                self.server.complain("", "a question is not one", str(error))
                return
            self._answer(conductor, *asked)
        except (ConnectionError, TimeoutError):
            # The usual end while a machine is saved: its device hangs up and
            # asks again once the machine goes on.
            log.debug("a device hung up")
        except ClusterError as error:
            # No answer, so the device asks again. A world that gets no further
            # runs out of time.
            log.warning("a machine was not saved, its device asks again: %s", error)

    def _answer(self, conductor: Conductor, machine: str, seq: int, question: dict[str, object]) -> None:
        try:
            value = conductor.answer(machine, seq, question)
        except Refused as refused:
            self.server.complain(machine, f"refused {machine}'s question {seq}", str(refused))
            send(self.request, {"seq": seq, "error": str(refused)})
            return
        except ClusterError:
            raise
        except Exception as error:  # noqa: BLE001 - said in the log; the world stays unknown
            where = "".join(traceback.format_tb(error.__traceback__))
            self.server.complain(f"engine for {machine}", f"{where}the engine failed at {machine}'s"
                                 f" question {seq}", f"{type(error).__name__}: {error}", logging.ERROR)
            return
        if value is not None:
            send(self.request, {"seq": seq, "value": value})


def remove_stale(path: Path) -> None:
    """Removes the socket that a killed engine left; one that hears stays."""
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
    daemon_threads = True
    request_queue_size = 128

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
        """Logs the first fault of a machine only, short and in one line: a
        broken guest may ask wrongly for ever, and the words are its own."""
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
        remove_stale(self._path)  # by now another engine may hear there
