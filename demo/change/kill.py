"""What is killed in a trial, and when. All of it comes from a fixed seed.

plan(seed, number, kinds) gives the same plan each time, whatever ran before. Half of the
kills of a program aim at a named step of the change, as the worker and control log it. The
others take a moment by chance, from the begin to 1.2 times the length of a change.

A server is lost in one of two ways, and the plan says which BEFORE the trial begins.
"no mix": at any moment, as above. "memory": in a window that lies inside what we promise,
because of what the lab does, and not because Virtax says so:
  window A  the change is open, the copies are changed, and the lab has not sent `commit`.
            Every machine that the change can reach has joined, and each one has a copy. A
            copy is only made of a machine that is whole in the shared pool and let go.
  window B  decided, and the lost server has no ticket. A ticket is only given after the
            decision, and the decision needs the last save. So the lab first stops the OTHER
            worker program, which has the last save to do. Then it sends `commit`, waits for
            each copy of the target to be safe (step "closed": saved AND let go), stops the
            target's worker program, and looks that it stands still. Only then the other one may go on and make the decision possible. To stop
            only the target's program is not enough: the last save could be quicker.

How something is hit belongs to the place where the trial runs (place.py).
"""
import random
import re
import subprocess
import threading
import time
from dataclasses import dataclass, replace

import record

COMMIT_STEPS = ("held", "saved", "copied", "joined", "closed", "decided", "ticket", "opened", "ended")
ABORT_STEPS = ("held", "saved", "copied", "joined", "decided", "ticket", "opened", "ended")
WAYS = ("window A", "window B", "window B", "no mix")     # of losing a server, each as likely
LINE = re.compile(r"change step=(\w+) id=(\S+) member=(\S+)(?: .*?side=(new|old))?")
# Why the worker did not hold a machine. Its log has colours.
OFF = re.compile(r"the hibernation is called off: (.*?) id=(\S+)")
COLOURS = re.compile(r"\x1b\[[0-9;]*m")
LATEST = 1.2          # of the length of a change that is not disturbed
AWAY = (12.0, 20.0)   # seconds that a server stays away: longer than dead_after, which is 10
EARLY = ("held", "saved", "copied", "joined", "closed")      # the steps before the decision
LATE = ("decided", "ticket", "opened")
PATIENCE = 40         # seconds for one part of window B


@dataclass(frozen=True)
class Plan:
    """One trial: what is asked, and what is hit. `after` is a share of a change's length."""
    number: int
    asked: str
    kind: str
    aim: str | None = None
    nth: int = 1          # the first or a later line with that step: each machine has one
    after: float = 0.0
    target: int = 0       # which server, where there are two
    away: float = 0.0
    wait: float = 0.0     # seconds until the next caller asks again
    promise: str = "memory"


def plan(seed, number, kinds, every=10, never=()):
    """The plan of one trial. Each tenth is left alone: it gives the length of a change.
    `never` has steps that cannot come in these trials, so nothing is aimed at them."""
    chance = random.Random(f"{seed}/{number}")
    asked = "abort" if chance.random() < 0.25 else "commit"
    wait, target = round(chance.uniform(0, 1), 3), chance.randrange(2)
    if number % every == 1 or not kinds:
        # The first must be a commit: later moments are a share of its length.
        return Plan(number, "commit" if number == 1 else asked, "none", wait=wait)
    kind, nth, after = chance.choice(kinds), chance.randint(1, 2), round(chance.uniform(0, LATEST), 4)
    steps = [step for step in (COMMIT_STEPS if asked == "commit" else ABORT_STEPS) if step not in never]
    aim = chance.choice(steps) if chance.random() < 0.5 else None
    # Machines live on without these programs. An open connection through a public port does too,
    # also without the ingress program. One through a host does not: tests/door.py measures both.
    if kind not in record.SERVERS:
        return Plan(number, asked, kind, aim, nth, after, target, 0.0, wait, "memory")
    way, away = chance.choice(WAYS), round(chance.uniform(*AWAY), 1)
    if way == "no mix":
        return Plan(number, asked, kind, aim, nth, after, target, away, wait, way)
    return Plan(number, "commit" if way == "window B" else asked, kind, way, 1, 0.0, target, away, wait)


def undisturbed(seed, number, kinds, never=()):
    """A round in which nothing is hit, for the price of a change alone."""
    return Plan(number, "commit", "none")


def early(seed, number, kinds, never=()):
    """Trials that ask for a commit, with each kill before the decision, when it can still cost
    the change. The moments are those of plan(), without the ones that come too late."""
    return chosen(seed, number, kinds, never, lambda made: made.aim in EARLY if made.aim else made.after < 0.85)


def late(seed, number, kinds, never=()):
    """The same with each kill while the decided change is carried out. It must still come to its end."""
    return chosen(seed, number, kinds, never, lambda made: made.aim in LATE)


def chosen(seed, number, kinds, never, good):
    """The first of many plans for this trial that asks for a commit and is good."""
    for again in range(1000):
        made = plan(f"{seed}/{again}", number, kinds, never=never)
        if made.kind == "none":
            return replace(made, asked="commit")
        if made.asked == "commit" and good(made):
            return made
    raise ValueError("no such moment was found")


def while_called(seed, number, kinds, never=()):
    """Trials whose machine c sleeps: the kill comes while a copy calls it, or soon after."""
    made = plan(seed, number, kinds, never=never)
    if made.kind == "none":
        return replace(made, asked="commit")
    after = round(random.Random(f"{seed}/{number}/call").uniform(0, 0.2), 3)       # seconds: Virtax cancels within half a second
    return replace(made, asked="commit", aim="called", after=after)


class Steps:
    """The steps of the change of these machines, read from programs that print the log as it
    grows. A worker that starts again tells the steps of older changes too, in new lines."""

    def __init__(self, commands, machines):
        self.machines = machines
        self.seen, self.off, self.news, self.over = [], [], threading.Condition(), False
        self.programs = [None] * len(commands)
        for number, command in enumerate(commands):
            threading.Thread(target=self._read, args=(number, command), daemon=True).start()

    def _read(self, number, command):
        """Follows one log. A server that dies ends this, so it begins again until stop()."""
        while not self.over:
            program = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                       errors="replace", stdin=subprocess.DEVNULL)
            self.programs[number] = program
            with program.stdout:
                for line in program.stdout:
                    self._add(line)
            program.wait()
            time.sleep(0.2)

    def _add(self, line):
        if off := OFF.search(COLOURS.sub("", line)):
            with self.news:
                if line not in (one[1] for one in self.off):
                    self.off.append((time.monotonic_ns(), line, *off.groups()))
        if found := LINE.search(line):
            with self.news:
                # A log that is read again after a cut gives the same lines. They are kept once.
                if line not in (one[1] for one in self.seen):
                    self.seen.append((time.monotonic_ns(), line, *found.groups()))
                    self.news.notify_all()

    def wait_for(self, step, nth, since, stop):
        """Waits for line number nth of this step after `since`. False when `stop` was set first."""
        with self.news:
            while sum(one[2] == step and one[0] >= since and one[4] in self.machines for one in self.seen) < nth:
                if stop.is_set():
                    return False
                self.news.wait(0.05)
        return True

    def took(self, step, since):
        """The machines that have taken this step."""
        with self.news:
            return {one[4] for one in self.seen if one[2] == step and one[0] >= since and one[4] in self.machines}

    def last(self, at, since):
        """The last step that was seen by this time, or "before"."""
        with self.news:
            names = [one[2] for one in self.seen if since <= one[0] <= at and one[2] in record.STEPS
                     and one[4] in self.machines]
        return names[-1] if names else "before"

    def lines(self, since, letters, name, changes):
        """The text of the steps file. Machine ids become letters, and others become "?",
        which the validator refuses: a strange machine in this change must not be overlooked.
        `changes` has the id of the change, as its callers heard it."""
        with self.news:
            rows = [one for one in self.seen if one[0] >= since and (one[3] in changes or one[4] in letters)]
        return "".join(f"{at} change step={step} id={name} member={letters.get(member, '?')}"
                       f"{f' side={side}' if side else ''}\n" for at, _, step, _, member, side in rows)

    def stop(self):
        self.over = True
        for program in filter(None, self.programs):
            program.terminate()


class Gate:
    """The point where the caller stops and waits for the lab: the copies are changed, and no
    `commit` was sent. It is a file in a folder, since the caller is a program of its own."""

    def __init__(self, folder, plan):
        self.folder = folder
        if plan.aim in record.WINDOWS:
            (folder / "stop-changed").touch()

    def reached(self, cancelled, end):
        while not (self.folder / "at-changed").exists():
            if cancelled.wait(0.02) or time.monotonic() > end:
                return False
        return True

    def called(self, cancelled, end):
        """Waits until the caller runs a command in a copy, which then calls machine c."""
        calls = self.folder / "calls"
        while not (calls.exists() and '"call": "exec"' in calls.read_text(encoding="utf-8")):
            if cancelled.wait(0.01) or time.monotonic() > end:
                return False
        return True

    def release(self):
        (self.folder / "stop-changed").unlink(missing_ok=True)


class Killer(threading.Thread):
    """Waits for the moment of the plan, and hits once. A moment that never comes is no kill."""

    def __init__(self, plan, steps, place, began, length, gate, status):
        super().__init__(daemon=True)
        self.plan, self.steps, self.place, self.began, self.length = plan, steps, place, began, length
        self.gate, self.status = gate, status
        self.cancelled, self.back = threading.Event(), threading.Event()
        self.hit_ns = self.step = self.target = self.error = None

    def _wait(self, what):
        """Waits until what() is true. False when the change ended first, or after PATIENCE."""
        end = time.monotonic() + PATIENCE
        while not what():
            if self.cancelled.wait(0.05) or time.monotonic() > end:
                return False
        return True

    def _decided(self):
        """What Virtax says. It only chooses the time of the kill, and is no proof."""
        return self.status().get("state") in ("committed", "done")

    def _all_copied(self):
        """Window A: a, b and c are members, and each has its copy, so none can join later."""
        now = self.status()
        members = {one.get("machine"): one.get("state") for one in now.get("members", [])}
        return now.get("state") == "open" and self.place.expected() == {
            machine for machine, state in members.items() if state == "copied"}

    def _window_b(self):
        """Brings the change to where it is decided and the target has no ticket."""
        target, other = self.plan.target, 1 - self.plan.target
        needed = self.place.members_on(target)
        self.place.stop_worker(other)
        try:
            self.gate.release()                     # the caller now sends `commit`
            if not self._wait(lambda: needed <= self.steps.took("closed", self.began)):
                return False
            if self._decided():                      # the other server has a member to save, so this cannot be
                raise RuntimeError("the change was decided while the last worker stood still")
            self.place.stop_worker(target)
        finally:
            self.place.go_on(other)
        return self._wait(self._decided)

    def _moment(self):
        """True when the moment has come."""
        aim = self.plan.aim
        if aim in record.WINDOWS:
            end = time.monotonic() + 2 * PATIENCE
            return (self.gate.reached(self.cancelled, end) and self._wait(self._all_copied)
                    and (aim == "window A" or self._window_b()))
        if aim == "called":
            return self.gate.called(self.cancelled, time.monotonic() + 2 * PATIENCE) and not self.cancelled.wait(self.plan.after)
        if aim:
            return self.steps.wait_for(aim, self.plan.nth, self.began, self.cancelled)
        due = self.began / 1e9 + self.plan.after * self.length
        return not self.cancelled.wait(max(0.0, due - time.monotonic()))

    def _hit(self):
        plan = self.plan
        # hit() returns the name of what it hit, or None when there was nothing to hit.
        target = self.place.hit(plan.kind, plan.target)
        if target:
            self.hit_ns, self.target = time.monotonic_ns(), target
            self.step = self.steps.last(self.hit_ns, self.began)
            self.gate.release()
            print(f"  KILL: {plan.kind} ({target}), the last step seen: {self.step}", flush=True)
            if plan.kind in record.SERVERS:
                time.sleep(plan.away)
                self.place.undo(plan.kind, plan.target)

    def run(self):
        try:
            if self.plan.kind != "none" and self._moment():
                self._hit()
        except (OSError, subprocess.SubprocessError, RuntimeError) as error:
            self.error = f"the kill went wrong: {error}"
        try:
            if self.plan.aim == "window B" and not self.hit_ns:
                self.place.go_on(self.plan.target)      # no program stays stopped after a window that failed
        except (OSError, subprocess.SubprocessError, RuntimeError) as error:
            self.error = f"{self.error or ''} a worker program may still be stopped: {error}"
        finally:
            self.gate.release()
            self.back.set()
