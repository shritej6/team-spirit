"""One recorded shot of Google's chip, chosen by DRAW, through NVIDIA's server.

usage: python3 -m chip.world FOLDER [DEVICE]

FOLDER is what `python3 -m chip.prepare` wrote. The server is started before the
draw, so every world is a copy of a machine in which it is already running. A
world passes when the decoder finds what happened to the logical value. With
DEVICE, such as /dev/qpu0, requests go there. Without it they go to stdout as
JSON, for the independent checker.

/dev/qpu0 is simulated. It only chooses the number of a shot. The shots themselves
are recordings of a real chip.
"""

from __future__ import annotations

import json
import os
import struct
import sys
import tempfile
from pathlib import Path

from .dataset import Shot
from .server import Client, Server, program

DRAW, VERDICT = 4, 5
TABLE = "shots"


class Device:
    """The driver's device. docs/INTERFACES.md, section 1, has the form of a request."""

    def __init__(self, path: str) -> None:
        self._file = os.open(path, os.O_RDWR)

    def _ask(self, what: int, number: int, text: str) -> str:
        data = text.encode()
        os.write(self._file, struct.pack("<5I", what, number, 0, 0, len(data)) + data)
        return os.read(self._file, 1 << 16).decode()

    def draw(self) -> int:
        return int(self._ask(DRAW, 0, TABLE))

    def verdict(self, passed: bool, note: str) -> None:
        self._ask(VERDICT, int(passed), note)


class Checker:
    """The same two requests as JSON, as checker/README.md describes them."""

    def draw(self) -> int:
        print(json.dumps({"cmd": "DRAW", "model": TABLE}), flush=True)
        return int(json.loads(sys.stdin.readline())["outcome"])

    def verdict(self, passed: bool, note: str) -> None:
        result = "pass" if passed else "fail"
        print(json.dumps({"cmd": "VERDICT", "result": result, "note": note}), flush=True)


def main(folder: Path, device: Device | Checker) -> None:
    """Draws one shot, decodes it, and gives the verdict. Without an answer of the decoder there is none."""
    outcomes = [Shot.parse(line) for line in (folder / "outcomes.txt").read_text().splitlines()]
    with tempfile.TemporaryDirectory() as work, \
            Server(program(), folder / "config.yaml", Path(work) / "log") as server:
        client = Client(server.port)
        client.decode("0" * len(outcomes[0].detectors))  # it works before the split
        shot = outcomes[device.draw()]
        found = client.decode(shot.detectors)
        device.verdict(found == shot.flipped, f"decoded as {found}, recorded {shot.flipped}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Device(sys.argv[2]) if len(sys.argv) > 2 else Checker())
