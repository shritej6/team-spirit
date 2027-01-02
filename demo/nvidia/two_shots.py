"""Two shots in a row through NVIDIA's decoder. One question to the quantum device
(simulated), a DRAW, says which errors happen in both. A shot is one run of a small
quantum memory. The decoder says from its measurements what to correct.

usage: two_shots.py CALL [DEVICE]      the program under test
       two_shots.py --model CHANCE     prints its error model

CALL is made between the shots: clear_corrections (cudaq-qec issue 1010) or
reset_decoder (the control). The second shot must be decoded as it is by a
decoder that saw nothing before it. With DEVICE, such as /dev/qpu0, requests go
there; without it they go to stdout as JSON, for the independent checker.

The decoder, the shots and the bug are those of repro/cudaq-qec-1010, unchanged.
"""

from __future__ import annotations

import json
import os
import struct
import sys

DRAW, VERDICT = 4, 5
FAULTS = 68  # those of one shot: sample_shot asks for this many random numbers


class Device:
    """Asks /dev/qpu0, in a machine."""

    def __init__(self, path: str) -> None:
        self._file = os.open(path, os.O_RDWR)

    def _ask(self, what: int, number: int, text: str) -> str:
        data = text.encode()
        os.write(self._file, struct.pack("<5I", what, number, 0, 0, len(data)) + data)
        return os.read(self._file, 1 << 16).decode()

    def draw(self, model: str) -> set[int]:
        answer = self._ask(DRAW, 0, model)
        return set() if answer == "none" else set(map(int, answer.split(",")))

    def verdict(self, passed: bool, note: str) -> None:
        self._ask(VERDICT, int(passed), note)


class Checker:
    """Asks the independent checker, which plays the device over stdin and stdout."""

    def draw(self, model: str) -> set[int]:
        print(json.dumps({"cmd": "DRAW", "model": model}), flush=True)
        return set(json.loads(sys.stdin.readline())["errors"])

    def verdict(self, passed: bool, note: str) -> None:
        result = "pass" if passed else "fail"
        print(json.dumps({"cmd": "VERDICT", "result": result, "note": note}), flush=True)


class Drawn:
    """In place of random.Random: each number is below any chance, or above."""

    def __init__(self, errors: set[int]) -> None:
        self._errors, self.asked = errors, 0

    def random(self) -> float:
        self.asked += 1
        return 0.0 if self.asked - 1 in self._errors else 1.0


def main(call: str, device: Device | Checker) -> None:
    """Decodes the second shot with the used decoder and a fresh one, and compares them."""
    import reproduce

    # All that is slow happens before the draw, once for every world.
    tested, fresh = reproduce.make_decoder(0.001), reproduce.make_decoder(0.001)
    errors = Drawn(device.draw("two-shots"))
    first, _ = reproduce.sample_shot(errors, 0.5)
    second, _ = reproduce.sample_shot(errors, 0.5)
    if errors.asked != 2 * FAULTS:
        sys.exit(f"the shots hold {errors.asked} faults, not {2 * FAULTS}")
    reproduce.decode(tested, first)
    getattr(tested, call)()
    got, right = reproduce.decode(tested, second), reproduce.decode(fresh, second)
    device.verdict(got == right, f"second shot decoded as {got}, by a fresh decoder as {right}")


if __name__ == "__main__":
    if sys.argv[1] == "--model":
        print(json.dumps({"two-shots": [sys.argv[2]] * (2 * FAULTS)}))
    else:
        main(sys.argv[1], Device(sys.argv[2]) if len(sys.argv) > 2 else Checker())
