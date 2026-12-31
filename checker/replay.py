"""Repeat a world outside Virtax: run the software and give it the recorded answers.

The checker plays the part of /dev/qpu0 over the program's stdin and stdout, one JSON
object per line. It works out each probability itself and compares it with the record.
"""
import json
import os
import signal
import subprocess
import threading
from fractions import Fraction

from .ledger import fraction
from .qsim import State, as_fraction

NOTHING = "none"  # the DRAW answer in which no error happened


class Mismatch(Exception):
    """The repeated run does not agree with the ledger."""


def read_models(text):
    """{"name": ["1/1000", ...]}: the chance of each error, all independent."""
    models = json.loads(text)
    if not isinstance(models, dict) or not all(isinstance(m, list) for m in models.values()):
        raise ValueError("error models must be lists of fractions, by name")
    models = {name: [fraction(p) for p in chances] for name, chances in models.items()}
    if any(p > 1 for chances in models.values() for p in chances):
        raise ValueError("an error chance is more than 1")
    return models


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


class Device:
    """Answers one program with the answers of one world."""

    def __init__(self, steps, models, tolerance):
        self.steps, self.models, self.tolerance = steps, models, tolerance
        self.used, self.state = 0, None

    def _next(self):
        if self.used == len(self.steps):
            raise Mismatch(f"the software asks for more than the {self.used} recorded answers")
        self.used += 1
        return self.steps[self.used - 1]

    def _measure(self, qubit):
        if self.state is None:
            raise ValueError("no RESET yet")
        self.state.check([qubit], 1)
        step = self._next()
        if step.answer not in ("0", "1"):
            raise Mismatch(f"{step.name!r}: a measurement cannot give {step.answer!r}")
        value = int(step.answer)
        exact = self.state.probability(qubit, value)
        if exact == (0, 0):
            raise Mismatch(f"{step.name!r}: this answer is impossible")
        if abs(as_fraction(exact) - step.p) > self.tolerance:
            raise Mismatch(f"{step.name!r}: p is {float(step.p):.12g}, "
                           f"should be {float(as_fraction(exact)):.12g}")
        self.state.collapse(qubit, value)
        return {"value": value}

    def _draw(self, name):
        if not isinstance(name, str) or name not in self.models:
            raise Mismatch(f"the error model {name!r} was not given to the checker")
        chances, step = self.models[name], self._next()
        errors, p = errors_in(step.answer, len(chances)), Fraction(1)
        for i, chance in enumerate(chances):
            p *= chance if i in errors else 1 - chance
        if p != step.p:
            raise Mismatch(f"{step.name!r}: p is {float(step.p):.12g}, should be {float(p):.12g}")
        return {"errors": errors}

    def reply(self, request):
        """The reply to everything except VERDICT. ValueError stands for EINVAL."""
        command = request.get("cmd")
        if command == "RESET":
            self.state = State(request.get("qubits"))
        elif command == "GATE":
            if self.state is None:
                raise ValueError("no RESET yet")
            self.state.gate(request.get("gate"), request.get("qubits"))
        elif command == "MEASURE":
            return self._measure(request.get("qubit"))
        elif command == "DRAW":
            return self._draw(request.get("model"))
        else:
            raise ValueError("unknown command")
        return {"ok": True}


def _talk(process, device):
    """Serve the program until it gives its verdict."""
    for line in process.stdout:
        try:
            request = json.loads(line)
        except ValueError:
            raise Mismatch(f"the software sent {line[:40]!r}, which is not JSON") from None
        if not isinstance(request, dict):
            raise Mismatch("the software sent something that is not a request")
        if request.get("cmd") == "VERDICT" and request.get("result") in ("pass", "fail"):
            if device.used < len(device.steps):
                raise Mismatch(f"a verdict after {device.used} of {len(device.steps)} answers")
            return {"pass": "passed", "fail": "failed"}[request["result"]]
        try:
            reply = device.reply(request)
        except ValueError:
            reply = {"error": "EINVAL"}
        process.stdin.write(json.dumps(reply) + "\n")
        process.stdin.flush()
    raise Mismatch("the software stopped without a verdict")


def _kill(process):
    """Stop the software and everything it started."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        # macOS answers this when the whole group has already ended.
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            raise PermissionError("cannot stop the software") from None


def run_once(command, steps, models, tolerance, timeout):
    """Run the software with the answers of one world and return its verdict."""
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               text=True, encoding="utf-8", errors="replace",
                               start_new_session=True)
    late = threading.Event()

    def stop():
        late.set()
        _kill(process)

    timer = threading.Timer(timeout, stop)
    timer.start()
    try:
        return _talk(process, Device(steps, models, tolerance))
    except (Mismatch, BrokenPipeError) as error:
        if late.is_set():
            raise Mismatch(f"no verdict within {timeout:g} seconds") from None
        raise Mismatch(str(error)) from None
    finally:
        timer.cancel()
        _kill(process)
        process.stdout.close()
        try:
            process.stdin.close()
        except BrokenPipeError:
            pass
        process.wait()


def world_problem(command, steps, state, models, tolerance, timeout, repeat):
    """Repeat one world. Return None when every run agrees with the ledger."""
    for _ in range(repeat):
        try:
            verdict = run_once(command, steps, models, tolerance, timeout)
        except Mismatch as error:
            return str(error)
        if verdict != state:
            return f"the ledger says {state}, the repeated run {verdict}"
    return None
