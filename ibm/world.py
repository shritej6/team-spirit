"""One recorded outcome of a quantum circuit, chosen by DRAW, read and judged.

usage: python3 -m ibm.world FOLDER [DEVICE]

FOLDER is one circuit's, from `python3 -m ibm.prepare`. Only this classical
program is copied, once for each different outcome. The quantum processor is
not here: it gave the records before. With DEVICE, such as /dev/qpu0, requests
go there. Without it they go to stdout as JSON, for the independent checker.
/dev/qpu0 is simulated. It only chooses the number of an outcome.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .decode import judge

TABLE = "shots"


class Checker:
    """The same requests as demo.qpu.Qpu, for the checker."""

    def draw(self, model: str) -> list[int]:
        print(json.dumps({"cmd": "DRAW", "model": model}), flush=True)
        return [int(json.loads(sys.stdin.readline())["outcome"])]

    def verdict(self, passed: bool, note: str) -> None:
        result = "pass" if passed else "fail"
        print(json.dumps({"cmd": "VERDICT", "result": result, "note": note}), flush=True)


def main(folder: Path, device) -> None:
    """Draws one outcome and gives its verdict."""
    circuit = (folder / "circuit.txt").read_text().strip()
    outcomes = (folder / "outcomes.txt").read_text().split()
    for bits in outcomes:
        judge(circuit, bits)  # all can be read, before the split
    [number] = device.draw(TABLE)
    device.verdict(*judge(circuit, outcomes[number]))


if __name__ == "__main__":
    if len(sys.argv) > 2:
        from demo.qpu import Qpu
        main(Path(sys.argv[1]), Qpu(sys.argv[2]))
    else:
        main(Path(sys.argv[1]), Checker())
