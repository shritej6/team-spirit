"""Stands in for a machine: a program whose whole memory is its answers so far.

usage: guest.py FOLDER MACHINE
The folder's NAME.json holds {"program", "answers"}, written after each
answer, so that a capture finds the machine with its next question open.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import time
from collections.abc import Generator
from pathlib import Path

from engine.server import receive, send

HALF = {"kind": "measure", "one": 1, "of": 2}
THIRD = {"kind": "measure", "one": 1, "of": 3}
Program = Generator[dict, str, bool]


def two_halves() -> Program:
    """Teleportation's shape: four worlds, all right."""
    yield HALF
    yield HALF
    return True


def uneven() -> Program:
    """Fails after 1 then 1: 1/3 of 1/2. Asks a third time after a 0."""
    first = yield THIRD
    if first == "0":
        yield HALF
    second = yield HALF
    return not (first == "1" and second == "1")


def noisy() -> Program:
    """Fails when two errors or more happen."""
    errors = yield {"kind": "draw", "model": "noise"}
    return errors == "none" or "," not in errors


def recorded() -> Program:
    """Fails on the third recorded shot."""
    return (yield {"kind": "draw", "model": "shots"}) != "2"


def mute() -> Program:
    """Never says how it went after a 1."""
    if (yield HALF) == "1":
        time.sleep(3600)
    return True


def lost() -> Program:
    yield {"kind": "draw", "model": "no such model"}
    return True


def endless() -> Program:
    while True:
        yield HALF


def _first_time(what: str) -> bool:
    """Whether this is the first machine to get here: what a copy cannot know."""
    try:
        (Path(sys.argv[1]) / what).touch(exist_ok=False)
    except FileExistsError:
        return False
    return True


def flaky() -> Program:
    """After a 1 it passes at first, and fails when it is run again."""
    return (yield HALF) == "0" or _first_time("flaky")


def fickle() -> Program:
    """After a 1 it ends at first, and asks for more when it is run again."""
    if (yield HALF) == "1" and not _first_time("fickle"):
        yield HALF
    return True


PROGRAMS = {program.__name__: program for program in (two_halves, uneven, noisy, recorded, mute, lost,
                                                  endless, flaky, fickle)}


def ask(machine: str, seq: int, question: dict) -> str:
    """As the device does: again and again until there is an answer."""
    while True:
        try:
            with socket.socket(socket.AF_UNIX) as stream:
                stream.connect(os.environ["ENGINE_SOCKET"])
                send(stream, {**question, "machine": machine, "seq": seq})
                answer = receive(stream)
            if "error" in answer:
                sys.exit(3)
            return answer["value"]
        except (ConnectionError, FileNotFoundError):
            time.sleep(0.02)


def main() -> None:
    memory, machine = Path(sys.argv[1]) / f"{sys.argv[2]}.json", sys.argv[2]
    state = json.loads(memory.read_text())
    program = PROGRAMS[state["program"]]()
    try:
        question = next(program)
        for answer in state["answers"]:
            question = program.send(answer)
        while True:
            answer = ask(machine, len(state["answers"]), question)
            state["answers"].append(answer)
            memory.with_suffix(".new").write_text(json.dumps(state))
            memory.with_suffix(".new").rename(memory)
            question = program.send(answer)
    except StopIteration as end:
        verdict = {"kind": "verdict", "result": "pass" if end.value else "fail", "note": ""}
        ask(machine, len(state["answers"]), verdict)
        time.sleep(3600)


if __name__ == "__main__":
    main()
