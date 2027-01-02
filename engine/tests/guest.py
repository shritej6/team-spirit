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
Program = Generator[dict, str, "bool | None"]  # none: another machine says how it went
RECEIVE = {"kind": "receive"}


def on(word: str, *numbers: object) -> dict:
    return {"kind": "register", "step": [word, *numbers]}


def tell(to: int, text: str) -> dict:
    return {"kind": "send", "to": to, "text": text}


def sender() -> Program:
    """Machine 0 of teleportation: gives half of a pair away, sends two bits."""
    yield on("reset", 3)
    for gate in (("H", 0), ("T", 0), ("H", 1), ("CX", 1, 2)):
        yield on("gate", *gate)
    yield on("give", 2, 1)
    yield on("gate", "CX", 0, 1)
    yield on("gate", "H", 0)
    first = yield on("measure", 0)
    second = yield on("measure", 1)
    yield tell(1, first + second)


def receiver(right: bool = True) -> Program:
    """Machine 1: corrects its qubit, undoes the state, and must measure 0."""
    first, second = yield RECEIVE
    if second == "1" and right:
        yield on("gate", "X", 2)
    if first == "1":
        yield on("gate", "Z", 2)
    for gate in "ZSTH":  # Z S T is T backwards
        yield on("gate", gate, 2)
    return (yield on("measure", 2)) == "0"


def wrong_receiver() -> Program:
    return (yield from receiver(right=False))


def payer() -> Program:
    """Pays until it hears that it was paid, three times at most."""
    for _ in range(3):
        yield tell(1, "pay")
        if (yield RECEIVE) == "paid":
            break
    yield tell(1, "end")


def shop(careful: bool = False) -> Program:
    """Loses one in three of its replies. Fails when it takes a payment twice."""
    taken = 0
    while (yield RECEIVE) == "pay":
        taken = 1 if careful else taken + 1
        lost = (yield THIRD) == "1"
        yield tell(0, "nothing" if lost else "paid")
    return taken == 1


def careful_shop() -> Program:
    return (yield from shop(careful=True))


def tosser() -> Program:
    """Tosses a coin at the same time as the other tossers do."""
    yield tell(0, (yield HALF))


def judge() -> Program:
    """Machine 0. Fails when both coins fall alike."""
    return (yield RECEIVE) != (yield RECEIVE)


def thief() -> Program:
    """Touches a qubit that the other machine holds."""
    yield on("reset", 2)
    yield on("give", 1, 1)
    yield on("gate", "X", 1)
    return True


def forger() -> Program:
    """Says itself what a measurement gave."""
    yield on("reset", 1)
    yield on("measured", 0, 1)
    return True


def idle() -> Program:
    yield RECEIVE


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


def patient() -> Program:
    """After a 1 it says nothing until the test lets it: its engine is at work for
    as long as the test needs, and not for a number of seconds."""
    if (yield HALF) == "1":
        while not (Path(sys.argv[1]) / "go").exists():
            time.sleep(0.02)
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


def counter() -> Program:
    """Machine 1: says every number once, for longer than a save takes."""
    for number in range(60):
        time.sleep(0.015)
        if number == 10:
            yield tell(2, "now")
        yield tell(0, str(number))


def in_order() -> Program:
    """Machine 0. Fails when a number is lost or comes again."""
    numbers = []
    while len(numbers) < 61:
        numbers.append((yield RECEIVE))
    numbers.remove("tossed")
    return numbers == [str(number) for number in range(60)]


def coins() -> Program:
    """Machine 2: has the others saved twice while they are busy."""
    yield RECEIVE
    yield HALF
    yield HALF
    yield tell(0, "tossed")


PROGRAMS = {program.__name__: program for program in (
    two_halves, uneven, noisy, recorded, mute, patient, lost, endless, flaky, fickle, sender, receiver,
    wrong_receiver, payer, shop, careful_shop, tosser, judge, thief, forger, idle, counter,
    in_order, coins)}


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
        if end.value is None:
            time.sleep(3600)
        verdict = {"kind": "verdict", "result": "pass" if end.value else "fail", "note": ""}
        ask(machine, len(state["answers"]), verdict)
        time.sleep(3600)


if __name__ == "__main__":
    main()
