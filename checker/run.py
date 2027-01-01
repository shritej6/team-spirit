"""Repeat a world outside Virtax: start its software and serve its requests.

Each program sends one JSON object per line on stdout and reads the replies on stdin.
A group of machines is several programs that run together. A world's record does not say
which machine asked each question. So when several wait at the same moment, the checker
tries one order after the other until the world repeats.
"""
import contextlib
import json
import os
import queue
import signal
import subprocess
import threading
from dataclasses import dataclass, replace
from fractions import Fraction

from .replay import Answers, Device, Group, Mismatch

LONGEST = 1 << 20  # letters in one request, as many as the engine takes
ORDERS = 64  # tried for one world before the checker gives up
RANDOM = {"MEASURE", "DRAW"}
PATIENCE = 8  # times longer to wait for a question, when a group does not repeat
VERDICTS = {"pass": "passed", "fail": "failed"}


@dataclass(frozen=True)
class Setup:
    commands: list      # one for each machine
    models: dict
    tolerance: Fraction = Fraction(1, 10**9)
    timeout: float = 30
    repeat: int = 2
    settle: float = 0.25  # how long another machine may take to ask as well


class Machine:
    """One program, and the thread that waits for its next request."""

    def __init__(self, command, heard):
        self.heard, self.thread = heard, None
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True, encoding="utf-8", errors="replace",
                                        start_new_session=True)

    def listen(self):
        self.thread = threading.Thread(target=self._hear, daemon=True)
        self.thread.start()

    def _hear(self):
        with contextlib.suppress(ValueError, OSError):  # closed while we waited
            self.heard.put((self, self.process.stdout.readline(LONGEST)))

    def tell(self, reply):
        try:
            self.process.stdin.write(json.dumps(reply) + "\n")
            self.process.stdin.flush()
        except BrokenPipeError:
            pass  # it has ended, and the next line we hear says so
        self.listen()

    def kill(self):
        """Stop the software and what it started, except a process that moved to a session
        of its own: nothing here finds that one again."""
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except PermissionError:
            # macOS answers this when the whole group has already ended.
            try:
                self.process.wait(5)
            except subprocess.TimeoutExpired:
                raise PermissionError("cannot stop the software") from None

    def close(self):
        self.kill()
        self.process.wait()
        if self.thread:
            self.thread.join(1)
        if not (self.thread and self.thread.is_alive()):
            self.process.stdout.close()
        with contextlib.suppress(BrokenPipeError):
            self.process.stdin.close()


class World:
    """Serves the machines of one world until one gives the verdict, which ends it for all."""

    def __init__(self, setup, steps, order):
        self.settle, self.order = setup.settle, order
        self.answers, self.heard = Answers(steps), queue.Queue()
        self.choices = []  # how many machines could have been next, for each choice
        self.machines, self.devices, self.waiting, self.ended = [], {}, {}, set()
        group = Group(len(setup.commands))
        try:
            for me, command in enumerate(setup.commands):
                self.machines.append(Machine(command, self.heard))
                self.devices[self.machines[-1]] = Device(
                    self.answers, setup.models, setup.tolerance, group, me)
        except OSError:
            self.close()
            raise

    def close(self):
        for machine in self.machines:
            machine.close()

    def kill(self):
        for machine in self.machines:
            machine.kill()

    def _take(self, machine, line):
        """Reply at once, or keep a request that needs a recorded answer or is a verdict."""
        if len(line) == LONGEST and not line.endswith("\n"):
            raise Mismatch(f"the software sent a line longer than {LONGEST} letters", "output")
        try:
            request = json.loads(line)
        except (ValueError, RecursionError):
            raise Mismatch(f"the software sent {line[:40]!r}, which is not JSON", "output") from None
        if not isinstance(request, dict):
            raise Mismatch("the software sent something that is not a request", "output")
        if self._must_wait(machine, request):
            self.waiting[machine] = request
        else:
            self._answer(machine, request)

    def _must_wait(self, machine, request):
        if request.get("cmd") == "VERDICT":
            return request.get("result") in ("pass", "fail")
        if request.get("cmd") == "RECEIVE":
            return self.devices[machine].must_wait()
        try:
            return self.devices[machine].random(request)
        except ValueError:
            return False  # its answer is EINVAL

    def _answer(self, machine, request):
        try:
            reply = self.devices[machine].reply(request)
        except ValueError:
            reply = {"error": "EINVAL"}
        machine.tell(reply)
        for other in self._with("RECEIVE"):
            if not self.devices[other].must_wait():
                self._answer(other, self.waiting.pop(other))

    def _with(self, *commands):
        """The machines that wait with one of these requests."""
        return [m for m in self.machines if self.waiting.get(m, {}).get("cmd") in commands]

    def _listen(self):
        """Hear requests until every machine waits or ended. When one already waits for more
        than a message, the others get only a while."""
        while set(self.machines) - set(self.waiting) - self.ended:
            try:
                machine, line = self.heard.get(timeout=self.settle if self._with("VERDICT", *RANDOM) else None)
            except queue.Empty:
                return
            if line:
                self._take(machine, line)
            else:
                self.ended.add(machine)

    def _choose(self, machines):
        """One of the machines that wait. `order` holds the choices to make."""
        if len(machines) == 1:
            return machines[0]
        turn = len(self.choices)
        self.choices.append(len(machines))
        return machines[min(self.order[turn] if turn < len(self.order) else 0, len(machines) - 1)]

    def _verdict(self):
        """The verdict, when a machine gave one and every recorded answer was used."""
        judges, used, recorded = self._with("VERDICT"), self.answers.used, len(self.answers.steps)
        if judges and used < recorded and not self._with(*RANDOM):
            raise Mismatch(f"a verdict after {used} of {recorded} answers")
        if not judges or used < recorded:
            return None
        given = {VERDICTS[self.waiting[m]["result"]]: m for m in judges}
        judge = self._choose([m for m in judges if m in given.values()])
        return VERDICTS[self.waiting[judge]["result"]]

    def serve(self):
        for machine in self.machines:
            machine.listen()
        while True:
            self._listen()
            verdict = self._verdict()
            if verdict:
                return verdict
            asking = self._with(*RANDOM)
            if not asking:
                raise Mismatch("the software stopped without a verdict", "stopped")
            # With one register, an answer to one machine can settle what another asked.
            settled = [m for m in asking if not self._must_wait(m, self.waiting[m])]
            machine = settled[0] if settled else self._choose(asking)
            self._answer(machine, self.waiting.pop(machine))


def run_once(setup, steps, order=()):
    """Run the software once. Return its verdict or the Mismatch, and the world as it ended."""
    world, late = World(setup, steps, order), threading.Event()

    def stop():
        late.set()
        world.kill()

    timer = threading.Timer(setup.timeout, stop)
    timer.start()
    try:
        return world.serve(), world
    except Mismatch as error:
        if late.is_set():
            error = Mismatch(f"no verdict within {setup.timeout:g} seconds", "time")
        return error, world
    finally:
        timer.cancel()
        world.close()


def _next_order(order, choices):
    """The order to try after `order`, or None after the last one."""
    order = [*order, *[0] * len(choices)][:len(choices)]
    while order:
        last = order.pop()
        if last + 1 < choices[len(order)]:
            return [*order, last + 1]
    return None


def _attempt(setup, steps, state, order):
    """The Mismatch when this order does not repeat the world, or None. How far it came, and its choices."""
    result, world = run_once(setup, steps, order)
    if isinstance(result, Mismatch):
        return result, world.answers.used, world.choices
    if result != state:
        problem = Mismatch(f"the ledger says {state}, the repeated run {result}", "differs")
        return problem, len(steps) + 1, world.choices
    return None, 0, world.choices


def world_problem(setup, steps, state):
    """Repeat one world. Return None when some order of the questions agrees every time,
    and a Mismatch when none does."""
    problem = _search(setup, steps, state)
    if problem and len(setup.commands) > 1:
        # Before the engine is blamed: a slow machine may have been the first to ask.
        problem = _search(replace(setup, settle=PATIENCE * setup.settle), steps, state)
    return problem


def _search(setup, steps, state):
    order, furthest, why, tried = [], -1, None, 0
    while order is not None and tried < ORDERS:
        problem, used, choices = _attempt(setup, steps, state, order)
        tried += 1
        if problem is None:
            break
        if used > furthest:
            furthest, why = used, problem
        order = _next_order(order, choices)
    else:
        if tried > 1:
            return Mismatch(f"{why} (tried {tried} orders of the questions)", why.kind)
        return _again(setup, steps, state, [], why)
    return _again(setup, steps, state, order, None)


def _again(setup, steps, state, order, first):
    """Runs a world until it ran `repeat` times, when `first` came of the first run. A world
    that ends as recorded only sometimes "varies": it neither agrees nor differs."""
    came = [first]
    while len(came) < setup.repeat and (came[-1] is None or came[-1].kind == "differs"):
        came.append(_attempt(setup, steps, state, order)[0])
    if came[-1] is not None and came[-1].kind != "differs":
        return came[-1]  # this run gave no verdict, so nothing can be said
    agreed = came.count(None)
    if 0 < agreed < len(came):
        return Mismatch(f"the ledger says {state}, and only {agreed} of {len(came)} repeated runs do", "varies")
    return came[0]
