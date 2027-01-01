"""Play the part of /dev/qpu0: give the software the recorded answers of one world.

Each probability is worked out here and compared with the record. `run` starts the software.
"""
import json
from collections import Counter, deque
from fractions import Fraction

from .ledger import fraction, no_repeated_keys
from .qsim import State, as_fraction

NOTHING = "none"  # the DRAW answer in which no error happened


class Mismatch(Exception):
    """The repeated run does not agree with the ledger, or gave nothing to compare.

    `kind` is the reason for a program to read. README.md lists them."""

    def __init__(self, text, kind="asks"):
        super().__init__(text)
        self.kind = kind


def _chances(name, model):
    """The fractions of an error model, or of a table: exactly one of its outcomes happens."""
    table = isinstance(model, dict)
    if table and set(model) != {"one_of"}:
        raise ValueError(f"table {name!r} needs the field one_of and no other")
    listed = model["one_of"] if table else model
    if not isinstance(listed, list):
        raise ValueError(f"model {name!r} is not a list of fractions")
    chances = [fraction(p) for p in listed]
    if not table and any(p > 1 for p in chances):
        raise ValueError(f"model {name!r}: an error chance is more than 1")
    if table and 0 in chances:
        raise ValueError(f"table {name!r}: outcome {chances.index(0)} has no chance")
    if table and sum(chances) != 1:
        raise ValueError(f"table {name!r}: the chances add up to {sum(chances)}, not to 1")
    return tuple(chances) if table else chances


def read_models(text):
    """{name: chances}. A list holds independent errors, a tuple the outcomes of a table."""
    models = json.loads(text, object_pairs_hook=no_repeated_keys)
    if not isinstance(models, dict):
        raise ValueError("models must be a JSON object, by name")
    return {name: _chances(name, model) for name, model in models.items()}


def table_problem(name, models, lines):
    """Count the recorded shots again, one on each line, and compare with table `name`."""
    table = models.get(name)
    if not isinstance(table, tuple):
        return f"there is no table {name!r} to compare with the records"
    seen = Counter(lines)  # keeps the order in which each record was first seen
    if len(seen) != len(table):
        return f"table {name!r} has {len(table)} outcomes, the records {len(seen)}"
    for number, (chance, count) in enumerate(zip(table, seen.values())):
        if chance != Fraction(count, len(lines)):
            return (f"table {name!r}: outcome {number} has the chance {chance}, "
                    f"the records give {count}/{len(lines)}")
    return None


def outcome_in(answer, count):
    """'7' means that outcome 7 of a table happened."""
    if not (answer.isascii() and answer.isdigit() and len(answer) < 10
            and str(int(answer)) == answer and int(answer) < count):
        raise Mismatch(f"answer {answer[:40]!r} is not the number of an outcome in the table")
    return int(answer)


def errors_in(answer, count):
    """'3,7' means errors 3 and 7. Only the sorted spelling is accepted."""
    if answer == NOTHING:
        return []
    parts = answer.split(",")
    if not all(part.isascii() and part.isdigit() and len(part) < 10 for part in parts):
        raise Mismatch(f"answer {answer[:40]!r} is not a list of errors")
    errors = [int(part) for part in parts]
    if errors != sorted(set(errors)) or ",".join(map(str, errors)) != answer or errors[-1] >= count:
        raise Mismatch(f"answer {answer[:40]!r} is not a sorted list of errors in the model")
    return errors


class Answers:
    """The recorded answers of one world, in order. All machines of a group share them."""

    def __init__(self, steps):
        self.steps, self.used = steps, 0

    def next(self):
        if self.used == len(self.steps):
            raise Mismatch(f"the software asks for more than the {self.used} recorded answers")
        self.used += 1
        return self.steps[self.used - 1]


class Register:
    """Qubits, and for a shared register the machine that holds each one."""

    def __init__(self, state=None, holders=None):
        self.state, self.holders = state, holders


class Group:
    """What the machines of one world share: the register, and messages under way."""

    def __init__(self, machines):
        self.register = Register(holders=[])
        self.letters = [deque() for _ in range(machines)]


class Device:
    """The quantum device of machine `me`. `random` tells which requests take a recorded answer."""

    def __init__(self, answers, models, tolerance, group, me):
        self.answers, self.models, self.tolerance = answers, models, tolerance
        self.group, self.me = group, me
        self.register = Register()

    def _shared(self):
        return self.register is self.group.register

    def _state(self, qubits, count):
        """The register's state, when this machine may touch these qubits."""
        if self.register.state is None:
            raise ValueError("no RESET yet")
        self.register.state.check(qubits, count)
        if self._shared() and any(self.register.holders[q] != self.me for q in qubits):
            raise Mismatch(f"machine {self.me} touches qubits {qubits}, and does not hold them all")
        return self.register.state

    def _reset(self, qubits, shared):
        if not shared:
            self.register = Register(State(qubits))
            return
        if type(qubits) is not int or qubits != 0:  # with 0 it uses what another machine set up
            state = State(qubits)
            self.group.register.state, self.group.register.holders = state, [self.me] * qubits
        self.register = self.group.register

    def _give(self, qubit, to):
        if not self._shared():
            raise ValueError("only a qubit of the shared register can be given away")
        self._state([qubit], 1)
        self._letters(to)
        self.register.holders[qubit] = to

    def _letters(self, to):
        if type(to) is not int or not 0 <= to < len(self.group.letters):
            raise Mismatch(f"there is no machine {to!r} in the group")
        return self.group.letters[to]

    def _send(self, to, text):
        if not isinstance(text, str):
            raise ValueError("a message is text")
        self._letters(to).append(text)

    def _chance_of_one(self, qubit):
        return as_fraction(self._state([qubit], 1).probability(qubit, 1))

    def random(self, request):
        """Whether this request has a recorded answer. A certain measurement has none."""
        if request.get("cmd") == "MEASURE":
            return self._chance_of_one(request.get("qubit")) not in (0, 1)
        return request.get("cmd") == "DRAW"

    def must_wait(self):
        """Whether a RECEIVE has no message to give yet."""
        return not self.group.letters[self.me]

    def _measure(self, qubit):
        one = self._chance_of_one(qubit)
        if one in (0, 1):
            return {"value": int(one)}
        step = self.answers.next()
        if step.answer not in ("0", "1"):
            raise Mismatch(f"{step.name!r}: a measurement cannot give {step.answer!r}")
        value = int(step.answer)
        exact = one if value else 1 - one
        if abs(exact - step.p) > self.tolerance:
            raise _wrong_chance(step, exact)
        self.register.state.collapse(qubit, value)
        return {"value": value}

    def _draw(self, name):
        if not isinstance(name, str) or name not in self.models:
            raise Mismatch(f"the model {name!r} was not given to the checker", "model")
        chances, step = self.models[name], self.answers.next()
        if isinstance(chances, tuple):
            outcome = outcome_in(step.answer, len(chances))
            reply, p = {"outcome": outcome}, chances[outcome]
        else:
            errors, p = set(errors_in(step.answer, len(chances))), Fraction(1)
            for i, chance in enumerate(chances):
                p *= chance if i in errors else 1 - chance
            reply = {"errors": sorted(errors)}
        if p != step.p:
            raise _wrong_chance(step, p)
        return reply

    def reply(self, request):
        """The reply to everything except VERDICT. ValueError stands for EINVAL."""
        try:
            return self._reply(request) or {"ok": True}
        except ValueError as error:
            if self._shared():  # the engine ends such a world without a verdict
                raise Mismatch(f"a request that the shared register refuses: {error}") from None
            raise

    def _reply(self, request):
        command = request.get("cmd")
        if command == "RESET":
            self._reset(request.get("qubits"), request.get("shared") is True)
        elif command == "GATE":
            qubits = request.get("qubits")
            self._state(qubits, 2 if request.get("gate") == "CX" else 1).gate(
                request.get("gate"), qubits)
        elif command == "MEASURE":
            return self._measure(request.get("qubit"))
        elif command == "DRAW":
            return self._draw(request.get("model"))
        elif command == "GIVE":
            self._give(request.get("qubit"), request.get("to"))
        elif command == "SEND":
            self._send(request.get("to"), request.get("text"))
        elif command == "RECEIVE":
            return {"text": self.group.letters[self.me].popleft()}
        else:
            raise ValueError("unknown command")
        return None


def _wrong_chance(step, exact):
    return Mismatch(f"{step.name!r}: p is {float(step.p):.12g}, should be {float(exact):.12g}")
