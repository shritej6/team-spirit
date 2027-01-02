"""Stands for a machine with its driver, its quantum device and the program in it.

usage: guest.py FOLDER MACHINE
fake_vx.py starts one process of this file for each simulated machine. A program
here is a generator: it yields a question and receives the answer. What it asks depends
on its answers alone, so these are its whole memory (`flaky` and `fickle` break this
rule on purpose).
FOLDER/MACHINE.json holds {"program", "answers"}, written after each answer. A
copy of that file is a saved machine, with its next question still open. A process
that starts from it runs the program again up to that question.

It talks to the engine over the real socket, in the real format. It does not copy
Linux, the disk, or the device's own simulator of qubits: a program for one machine
states the chance of its measurement itself. Only the steps on a shared register
(`on`) are worked out, by the engine. Some programs below have a fault on purpose.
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

# Measurements whose chance to give 1 is one of `of` parts.
HALF = {"kind": "measure", "one": 1, "of": 2}
THIRD = {"kind": "measure", "one": 1, "of": 3}
# Returns whether it passed, or none when another machine of its group gives the verdict.
Program = Generator[dict, str, "bool | None"]
RECEIVE = {"kind": "receive"}


def on(word: str, *numbers: object) -> dict:
    """The question for one step on the shared register, such as `on("gate", "H", 0)`."""
    return {"kind": "register", "step": [word, *numbers]}


def tell(to: int, text: str) -> dict:
    """A message to machine number `to` of the group."""
    return {"kind": "send", "to": to, "text": text}


def sender() -> Program:
    """Machine 0 of teleportation. It makes a state in qubit 0 and a linked pair in qubits 1
    and 2, gives qubit 2 away, and sends the two bits that it measures."""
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
    """Machine 1. It corrects qubit 2 by the two bits. Then it undoes the gates that made
    the state, so a right qubit must measure 0."""
    first, second = yield RECEIVE
    if second == "1" and right:
        yield on("gate", "X", 2)
    if first == "1":
        yield on("gate", "Z", 2)
    for gate in "ZSTH":  # Z, S and T together undo T: eight T are no turn
        yield on("gate", gate, 2)
    return (yield on("measure", 2)) == "0"


def wrong_receiver() -> Program:
    """Leaves one of the two corrections out."""
    return (yield from receiver(right=False))


def payer() -> Program:
    """Machine 0. Pays until it hears that it has paid, three times at most."""
    for _ in range(3):
        yield tell(1, "pay")
        if (yield RECEIVE) == "paid":
            break
    yield tell(1, "end")


def shop(careful: bool = False) -> Program:
    """Machine 1. One in three of its replies is lost, which is a random question. It fails
    when it takes a payment twice, unless it is `careful`."""
    taken = 0
    while (yield RECEIVE) == "pay":
        taken = 1 if careful else taken + 1
        lost = (yield THIRD) == "1"
        yield tell(0, "nothing" if lost else "paid")
    return taken == 1


def careful_shop() -> Program:
    """Knows a payment that comes again, and takes it once."""
    return (yield from shop(careful=True))


def tosser() -> Program:
    """Tosses a coin and tells machine 0. Two of these ask at the same time."""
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
    """Machine 1 beside `thief` or `forger`: waits for a message that never comes."""
    yield RECEIVE


def two_halves() -> Program:
    """Teleportation's shape: four worlds, all right."""
    yield HALF
    yield HALF
    return True


def uneven() -> Program:
    """Fails after 1 and then 1, a chance of 1/3 times 1/2. After a 0 it asks one more
    question, so its histories have different lengths."""
    first = yield THIRD
    if first == "0":
        yield HALF
    second = yield HALF
    return not (first == "1" and second == "1")


def noisy() -> Program:
    """Draws from the error model `noise`. The answer is "none", "2" or such as "0,2". It
    fails when two errors or more happen."""
    errors = yield {"kind": "draw", "model": "noise"}
    return errors == "none" or "," not in errors


def recorded() -> Program:
    """Draws one recorded shot (one run of an experiment) from a table. Fails on the third."""
    return (yield {"kind": "draw", "model": "shots"}) != "2"


def mute() -> Program:
    """After a 1 it never gives a verdict."""
    if (yield HALF) == "1":
        time.sleep(3600)
    return True


def patient() -> Program:
    """After a 1 it says nothing until the test makes the file `go`. So its engine is at
    work for as long as the test needs."""
    if (yield HALF) == "1":
        while not (Path(sys.argv[1]) / "go").exists():
            time.sleep(0.02)
    return True


def lost() -> Program:
    """Asks for an error model that the engine does not have."""
    yield {"kind": "draw", "model": "no such model"}
    return True


def endless() -> Program:
    """Never stops to ask."""
    while True:
        yield HALF


def _first_time(what: str) -> bool:
    """Whether this is the first machine to get here. The file stands for what a program must
    not use: something outside its machine, which changes from run to run."""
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
    """Machine 1. Sends each number once. This takes about a second, longer than a save."""
    for number in range(60):
        time.sleep(0.015)
        if number == 10:
            yield tell(2, "now")
        yield tell(0, str(number))


def in_order() -> Program:
    """Machine 0. Hears 60 numbers and the word "tossed". Fails when a number is lost, comes
    again or comes too early."""
    numbers = []
    while len(numbers) < 61:
        numbers.append((yield RECEIVE))
    numbers.remove("tossed")
    return numbers == [str(number) for number in range(60)]


def coins() -> Program:
    """Machine 2. Its two questions make the engine save all three while the others are busy."""
    yield RECEIVE
    yield HALF
    yield HALF
    yield tell(0, "tossed")


PROGRAMS = {program.__name__: program for program in (
    two_halves, uneven, noisy, recorded, mute, patient, lost, endless, flaky, fickle, sender, receiver,
    wrong_receiver, payer, shop, careful_shop, tosser, judge, thief, forger, idle, counter,
    in_order, coins)}


def ask(machine: str, seq: int, question: dict) -> str:
    """Asks as the device does: again and again until there is an answer. A question that the
    engine refuses ends this process, and the real device would report an error."""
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
    """Runs the program from its saved answers, and then gives its verdict."""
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
            # Renamed when it is whole: a capture can copy it at any moment.
            memory.with_suffix(".new").write_text(json.dumps(state))
            memory.with_suffix(".new").rename(memory)
            question = program.send(answer)
    except StopIteration as end:
        if end.value is None:
            time.sleep(3600)
        verdict = {"kind": "verdict", "result": "pass" if end.value else "fail", "note": ""}
        ask(machine, len(state["answers"]), verdict)
        time.sleep(3600)  # a machine runs on after its program, until the engine removes it


if __name__ == "__main__":
    main()
