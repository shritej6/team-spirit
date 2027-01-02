"""The program of each machine in a group of three. The machines send each other
numbered messages and log them. So we can count what a copy of the group lost,
doubled, reordered or made impossible. docs/GROUPS.md has the results.

`left` and `right` always have a few messages under way in both directions: for
each message that arrives, one is sent back. `coin` asks the quantum device
(simulated) some questions, and at each one the whole group is copied. Then `coin`
stops the others, and `left` compares the logs of both.

Each message has a number and the time at which it was made, in microseconds. A
copy that makes message 7 again makes it at another time. So a message that was
received, and is not in its sender's log with the same time, was never sent by
this sender: it came from another history.

usage: group.py left|right|coin[:CUTS]
"""

import base64
import json
import random
import sys
import time
import zlib

LEFT, RIGHT, COIN = range(3)
WINDOW = 4                                # messages under way in each direction
PACE = 0.01                               # seconds from a message to its reply
CUTS = 3
PIECE = 3900                              # letters: a request holds 4,096 bytes
KINDS = ("lost", "doubled", "reordered", "impossible")


def count(sent, got):
    """What went wrong in one direction. Both are lists of [number, time]."""
    known, heard = set(map(tuple, sent)), set(map(tuple, got))
    numbers = [number for number, _ in got]
    return {"lost": len(known - heard),
            "doubled": len(numbers) - len(set(numbers)),
            "reordered": sum(later < before for before, later in zip(numbers, numbers[1:])),
            "impossible": len(heard - known)}


def pack(value):
    """`value` as short text. A note and a message hold only text."""
    return base64.b64encode(zlib.compress(json.dumps(value, separators=(",", ":")).encode(), 9)).decode()


def unpack(text):
    return json.loads(zlib.decompress(base64.b64decode(text)))


def judge(left, right):
    """(passed, note): the counts of both directions, then both logs. Logs that are
    too long for one request are left out, and the counts stay."""
    ways = {"left to right": count(left["sent"], right["got"]),
            "right to left": count(right["sent"], left["got"])}
    note = json.dumps({"sent": len(left["sent"]) + len(right["sent"]), **{
        kind: sum(way[kind] for way in ways.values()) for kind in KINDS}})
    logs = pack([left["sent"], left["got"], right["sent"], right["got"]])
    passed = not any(any(way.values()) for way in ways.values())
    return passed, f"{note}\n{logs}" if len(note) + len(logs) < PIECE else note


class Member:
    """One machine's program. All that it knows is in `state`, which is plain
    data, so that the simulated cluster can copy it too. `question` is what it
    asks now; `hear` takes the answer and makes the next question."""

    def __init__(self, role, state=None):
        name, _, cuts = role.partition(":")
        self.me = ["left", "right", "coin"].index(name)
        self.state = state or {"sent": [], "got": [], "stopped": False, "ended": False,
                               "parts": [], "to do": []}
        if state is None:
            if self.me == COIN:
                self._do(*[{"kind": "draw", "model": "cut", "wait": random.uniform(0.1, 0.4)}
                           for _ in range(int(cuts or CUTS))])
                self._do(self._tell(LEFT, "stop"), self._tell(RIGHT, "stop"))
            else:
                for _ in range(WINDOW):
                    self._message()
            self._next()

    @property
    def question(self):
        return self.state["question"]

    def hear(self, answer):
        """Takes the answer to `question`, and makes the next one."""
        if self.question["kind"] == "receive":
            self._received(*answer.split(" ", 1))
        self._next()

    def _do(self, *questions):
        self.state["to do"] += questions

    @staticmethod
    def _tell(to, text):
        return {"kind": "send", "to": to, "text": text}

    def _message(self):
        """Logged before it is sent: a log never misses what is under way."""
        sent = self.state["sent"]
        sent.append([len(sent), time.time_ns() // 1000])
        self._do({**self._tell(1 - self.me, "message {} {}".format(*sent[-1])), "wait": PACE})

    def _received(self, word, rest=""):
        """Does what a message asks for. After "stop" or "end" a machine makes no new
        messages. "end" is the last thing that the other sends before its log."""
        state = self.state
        if word == "message":
            state["got"].append([int(number) for number in rest.split()])
            if not (state["stopped"] or state["ended"]):
                self._message()
        elif word == "stop":
            state["stopped"] = True
            self._do(self._tell(1 - self.me, "end"))
        elif word == "end":
            state["ended"] = True
        elif word == "log":
            state["parts"].append(rest)
        if word in ("stop", "end") and state["stopped"] and state["ended"] and self.me == RIGHT:
            self._report()

    def _report(self):
        """Sends the logs of `right` to `left`, in as many pieces as they need."""
        text = pack({"sent": self.state["sent"], "got": self.state["got"]})
        pieces = [text[at:at + PIECE] for at in range(0, len(text), PIECE)]
        self._do(*[self._tell(LEFT, f"log {len(pieces)} {piece}") for piece in pieces])

    def _next(self):
        """The next question, or none once this machine has nothing more to do."""
        state, parts = self.state, self.state["parts"]
        if state["to do"]:
            state["question"] = state["to do"].pop(0)
        elif self.me == COIN or (self.me == RIGHT and state["stopped"] and state["ended"]):
            state["question"] = None
        elif self.me == LEFT and parts and len(parts) == int(parts[0].split()[0]):
            passed, note = judge(state, unpack("".join(part.split()[1] for part in parts)))
            state["question"] = {"kind": "verdict", "result": "pass" if passed else "fail", "note": note}
        else:
            state["question"] = {"kind": "receive"}


def ask(device, question):
    """Asks /dev/qpu0, by the requests of docs/INTERFACES.md."""
    match question["kind"]:
        case "draw":
            return device._ask(4, text=question["model"])
        case "verdict":
            return device.verdict(question["result"] == "pass", question["note"])
        case "send":
            return device._ask(6, question["to"], text=question["text"])
        case "receive":
            return device._ask(7)


def main(role):
    """Runs one machine: asks each question of the device, until there is none."""
    from qpu import Qpu  # only in a machine with the device
    device, member = Qpu(), Member(role)
    while member.question:
        time.sleep(member.question.get("wait", 0))
        answer = ask(device, member.question)
        if member.question["kind"] == "verdict":
            break
        member.hear(answer)


if __name__ == "__main__":
    main(*sys.argv[1:])
