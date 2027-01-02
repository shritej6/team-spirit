"""The upgrade to quantum-safe encryption, saved in the middle.

Runs in the machine. nginx runs with customers connected. The upgrade runs under a
stepper, and while it is held just before one of its steps, this program asks
/dev/qpu0, the simulated quantum device. So the saved machine holds the half-done
upgrade, at that very step. Every answer goes on from there in a copy.

usage: instant.py walk HOW FROM TO    at each step from FROM to TO: 0 goes on and
                                      is saved again, 1 is killed here, 2 goes on
       instant.py many HOW STEP [SECONDS]   many copies that are all killed at STEP, from
                                      several machines that each started nginx anew. A
                                      crash is reported, and that takes so many seconds
       instant.py pairs HOW FROM TO   killed at a step from FROM to TO, then the
                                      second upgrade is saved and killed at each of its own
       instant.py given HOW I[,J]     no device: killed at step I, then at step J of
                                      the second upgrade. 0 is not killed
HOW is now, before or cut, as in demo/upgrade/mission.py; or `twice`, a planted
fault that needs two kills; or `slip`, a planted fault of this program: nginx
changes after the look and before the save, so the copies hold another state.

The note of a verdict is words, a new line, and JSON.
"""
import fcntl
import json
import os
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "upgrade")]
import held  # noqa: E402
import look  # noqa: E402
import mission  # noqa: E402

PID_FILE = Path("/run/nginx.pid")
REPORTER = Path("/var/lib/slow-reporter")
RESEED = 0x5207                           # RNDRESEEDCRNG
SAVED_AGAIN, KILLED, ALONE = 0, 1, 2      # the answers at a step


def command(how, master):
    """The command of this upgrade. `slip` runs the fixed one: its fault is in `saved`."""
    if how == "twice":
        return mission.python(HERE / "twice.py", "apply", "--pid", master)
    return mission.command("now" if how == "slip" else how, master)


def start_nginx():
    """Starts nginx, and waits for its main process and two workers. Returns the main process."""
    subprocess.run(["nginx"], check=True)
    until = time.monotonic() + 30
    while time.monotonic() < until:
        text = PID_FILE.read_text().strip() if PID_FILE.exists() else ""
        if text and len(mission.Server(int(text)).processes()) == 3:
            return int(text)
        time.sleep(0.002)
    raise SystemExit("nginx did not start")


def own_randomness(number):
    """Copies of one machine would draw the same random numbers, and nginx would
    lie at the same addresses. This gives each copy numbers of its own."""
    with open("/dev/urandom", "wb", 0) as device:
        device.write(f"{number} {time.time_ns()}".encode())
        fcntl.ioctl(device, RESEED)


class Given:
    """Answers in place of the device: kill at these steps, and never ask again."""

    def __init__(self, first, again):
        self.steps = {"here": first, "first": first, "again": again}

    def asks(self, model, number):
        """Whether the upgrade called `model` (here, first or again) is to be killed at this step."""
        return self.steps[model] == number

    def draw(self, _model):
        return KILLED


class Device:
    """The simulated quantum device. Each question to it saves the machine, and each
    answer goes on in a copy."""

    def __init__(self):
        from qpu import Qpu               # only in a machine with the device
        self.qpu = Qpu()

    def asks(self, _model, _number):
        return True

    def draw(self, model):
        (answer,) = self.qpu.draw(model)
        return answer


class Upgrade:
    """One nginx with its customers, and the upgrades that are tried on it."""

    def __init__(self, how, device):
        self.how, self.device, self.master = how, device, start_nginx()
        self.nginx = mission.Server(self.master).processes()
        self.customers = mission.Customers(mission.Server(self.master))
        self.customers.ask_before()
        self.names = {pid: f"worker {n}" if n else "master" for n, pid in enumerate(self.nginx)}
        self.facts = {}

    def saved(self, model, number, step, processes):
        """Asks the device in the middle of the upgrade. Its answer, once this
        machine or copy is sure that it holds what was saved."""
        before, marker = look.at_rest(self.nginx, processes), secrets.token_hex(8)
        if self.how == "slip":
            os.kill(self.nginx[1], signal.SIGSTOP)
            time.sleep(0.05)
        answer = self.device.draw(model)
        found = look.look(self.nginx, processes)
        if self.how == "slip":
            os.kill(self.nginx[1], signal.SIGCONT)
        self.facts[model] = {
            "step": number, "name": step, "answer": answer, "marker": marker,
            "changed": look.differences(before, found), "state": look.whole(found), "found": look.small(found)}
        return answer

    def run(self, model, first, last):
        """One upgrade that is saved at the steps from `first` to `last`."""
        asking, killed = True, 0

        def at(number, step, processes):
            nonlocal asking, killed
            if not (asking and first <= number <= last and self.device.asks(model, number)):
                return False
            answer = self.saved(model, number, step, processes)
            asking = answer == SAVED_AGAIN
            killed = number if answer == KILLED else 0
            return bool(killed)

        done, code = held.run(command(self.how, self.master), self.names, at, stdout=subprocess.DEVNULL)
        if code != (-signal.SIGKILL if killed else 0):
            raise SystemExit(f"killed at {killed}, but the upgrade ended with {code} after {done}")
        self.facts[f"{model}_steps"] = {"count": len(done), "hash": look.short_hash("\n".join(done))}
        return killed, done

    def judge(self):
        """What is wrong for the customers now, and after one more upgrade."""
        crash, wrong = look.Crash(self.master), self.customers.cut_off()
        self.facts["after"] = {"agent_in": [look.loaded(pid) for pid in self.nginx],
                               "main_process": mission.alive(self.master)}
        again = self.how if self.how in ("now", "before") else "now"
        wrong = wrong or mission.again(self.customers, self.master, again)
        wrong += self.customers.main_process()
        # Changes no verdict: demo/upgrade does not look for this either.
        self.facts["crash"] = crash.facts()
        return wrong

    def verdict(self, words):
        """(passed, note)"""
        wrong = self.judge()
        return not wrong, f"{words}: {'; '.join(wrong) or 'nobody cut off'}\n{json.dumps(self.facts)}"


def words_of(killed, done, which=""):
    """What was done, in words. `which` says which upgrade is meant, when there are two."""
    return f"{which}killed before step {killed}, {done[-1]}" if killed else f"{which}not killed"


def one_kill(upgrade, model, first, last):
    """One upgrade that is killed at one step or not at all. Returns (passed, note)."""
    killed, done = upgrade.run(model, first, last)
    if not killed:
        upgrade.facts["ending"] = look.ending(upgrade.nginx)
    return upgrade.verdict(words_of(killed, done))


def two_kills(upgrade, first, last):
    """The second upgrade is to repair what the first left, and is killed too."""
    killed, done = upgrade.run("first", first, last)
    words = words_of(killed, done)
    if not killed:
        return upgrade.verdict(words)
    wrong = upgrade.customers.cut_off() + upgrade.customers.main_process()
    if wrong:
        return False, f"{words}: {'; '.join(wrong)}\n{json.dumps(upgrade.facts)}"
    killed, done = upgrade.run("again", 1, sys.maxsize)
    return upgrade.verdict(f"{words}; {words_of(killed, done, 'the second upgrade ')}")


def slow_reporter(seconds):
    """Linux gives the memory of a crashed process to this program, and the
    process looks alive until it ends. Ubuntu has one on ordinary computers."""
    REPORTER.write_text(f"#!/bin/sh\nsleep {seconds}\ncat >/dev/null\n")
    REPORTER.chmod(0o755)
    Path("/proc/sys/kernel/core_pattern").write_text(f"|{REPORTER}\n")


def many(how, step, seconds=None):
    """Kills at one step in every copy. The first question makes places: machines that start
    nginx each for itself. The second makes copies of each, all from the same instant.
    Returns the device and the verdict."""
    device = Device()
    if seconds:
        slow_reporter(seconds)
    place = device.draw("place")          # these copies each start nginx anew
    own_randomness(place)
    upgrade = Upgrade(how, device)
    upgrade.facts["place"] = place

    def at(number, name, processes):
        if number == step:
            upgrade.saved("copy", number, name, processes)
        return number == step

    done, code = held.run(command(how, upgrade.master), upgrade.names, at, stdout=subprocess.DEVNULL)
    if len(done) != step or code != -signal.SIGKILL:
        raise SystemExit(f"not killed at step {step}: {code} after {done}")
    return device, upgrade.verdict(words_of(step, done))


def main(what, how, *numbers):
    """Runs one of the usages above. `given` prints its verdict, the others tell the device."""
    if what == "given":
        first, _, again = numbers[0].partition(",")
        upgrade = Upgrade(how, Given(int(first), int(again or 0)))
        passed, note = (two_kills(upgrade, 1, sys.maxsize) if again
                        else one_kill(upgrade, "here", 1, sys.maxsize))
        words, _, facts = note.rpartition("\n")     # a program's own words can have lines
        print(json.dumps({"passed": passed, "note": words, "facts": json.loads(facts)}))
        return
    if what == "many":
        device, verdict = many(how, int(numbers[0]), *map(float, numbers[1:]))
    else:
        numbers = map(int, numbers)
        device = Device()
        upgrade = Upgrade(how, device)
        verdict = one_kill(upgrade, "here", *numbers) if what == "walk" else two_kills(upgrade, *numbers)
    device.qpu.verdict(*verdict)


if __name__ == "__main__":
    main(*sys.argv[1:])
