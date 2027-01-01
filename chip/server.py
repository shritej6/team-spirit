"""Starts NVIDIA's decoding server and asks it for corrections over UDP.

The messages are those of MESSAGE_FORMAT.md in NVIDIA/cudaq-qec 0.9.1.
"""

from __future__ import annotations

import os
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import TracebackType

ASK, REPLY = 0x43555152, 0x43555153
ENQUEUE, CORRECTIONS, RESET = 0x7ED8BE82, 0x882D5BA1, 0x977A59CF
HEADER = struct.Struct("<IIIIQ")
NOT_READY = 4
TRIES = 50
PROC = Path("/proc")  # a Mac has none


class ServerError(RuntimeError):
    pass


class Client:
    """One decoder of a running server."""

    def __init__(self, port: int, seconds: float = 2.0) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.connect(("127.0.0.1", port))
        self._socket.settimeout(seconds)
        self._number = 0

    def close(self) -> None:
        self._socket.close()

    def _ask(self, function: int, payload: bytes) -> tuple[int, bytes]:
        self._number += 1
        self._socket.send(HEADER.pack(ASK, function, len(payload), self._number, 0) + payload)
        try:
            reply = self._socket.recv(65536)
        except (TimeoutError, ConnectionError) as error:
            raise ServerError(f"the decoding server does not answer: {error}") from None
        if len(reply) < HEADER.size:
            raise ServerError(f"a reply of only {len(reply)} bytes")
        magic, status, size, number, _ = HEADER.unpack_from(reply)
        if magic != REPLY or number != self._number:
            raise ServerError(f"not the reply to request {self._number}")
        body = reply[HEADER.size:HEADER.size + size]
        if len(body) != size:
            raise ServerError(f"a reply cut short: {len(body)} of {size} bytes")
        return status, body

    def _do(self, what: str, function: int, payload: bytes) -> None:
        status, _ = self._ask(function, payload)
        if status:
            raise ServerError(f"{what} failed with status {status}")

    def decode(self, detectors: str) -> int:
        """1 if the logical value flipped, says the decoder. Never a guess."""
        self._do("reset", RESET, struct.pack("<Q", 0))
        bits = int(detectors[::-1], 2).to_bytes((len(detectors) + 7) // 8, "little")
        self._do("sending a shot", ENQUEUE, struct.pack("<4Q", 0, 0, 0, len(detectors)) + bits)
        for _ in range(TRIES):
            status, body = self._ask(CORRECTIONS, struct.pack("<QQB", 0, 1, 0))
            if status != NOT_READY:
                break
            time.sleep(0.001)
        if status or len(body) != 1 or body[0] > 1:
            raise ServerError(f"no correction: status {status}, answer {body.hex() or 'empty'}")
        return body[0]


class Server:
    """The server as a process of ours, from its start until `with` ends."""

    def __init__(self, program: str, config: Path, log: Path) -> None:
        started = time.monotonic()
        libraries = Path(program).resolve().parent.parent / "lib"
        with log.open("w") as output:
            self._process = subprocess.Popen(
                [program, f"--config={config}", "--port=0", "--timeout=86400",
                 f"--transport={libraries / 'libcudaq-realtime-bridge-udp.so'}"],
                env={**os.environ, "LD_LIBRARY_PATH": str(libraries)},
                stdout=output, stderr=subprocess.STDOUT)
        try:
            self.port = self._wait(log)
        except BaseException:
            self.stop()
            raise
        self.start_seconds = time.monotonic() - started

    def _wait(self, log: Path) -> int:
        end = time.monotonic() + 60
        while time.monotonic() < end:
            ready = re.search(r"^QEC_DECODING_SERVER_READY port=(\d+) .*\n", log.read_text(), re.M)
            if ready:
                return int(ready[1])
            if self._process.poll() is not None:
                break
            time.sleep(0.002)
        raise ServerError(f"the decoding server did not start: {log.read_text()[-500:]}")

    def peak_memory(self) -> int:
        """The most memory it has held so far, in bytes, shared libraries included.
        Ask this last: where there is no /proc, only its end tells, so this stops it."""
        if self._process.poll() is not None:
            raise ServerError("the decoding server has stopped")
        if not PROC.is_dir():
            return self._memory_at_end()
        status = (PROC / str(self._process.pid) / "status").read_text()
        found = re.search(r"^VmHWM:\s+(\d+) kB$", status, re.M)
        if not found:
            raise ServerError("the decoding server has stopped")
        return int(found[1]) * 1024

    def _memory_at_end(self) -> int:
        """Stops the server, and gives what the system counted for this one process."""
        number = self._process.pid
        os.kill(number, signal.SIGTERM)
        late = threading.Timer(5, os.kill, (number, signal.SIGKILL))
        late.start()
        try:
            _, status, used = os.wait4(number, 0)
        finally:
            late.cancel()
        self._process.returncode = os.waitstatus_to_exitcode(status)  # nobody can wait for it again
        return used.ru_maxrss * (1 if sys.platform == "darwin" else 1024)  # a Mac counts in bytes

    def stop(self) -> None:
        self._process.terminate()
        try:
            self._process.wait(5)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()

    def __enter__(self) -> Server:
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None,
                 trace: TracebackType | None) -> None:
        self.stop()


def program() -> str:
    built = Path(__file__).with_name("build") / "bin/decoding_server"
    return os.environ.get("DECODING_SERVER", str(built))
