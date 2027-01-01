"""If the upgrade to quantum-safe encryption is killed at any step, is a
customer cut off?

Customers hold connections to a running nginx. The shield upgrades it, and is
killed just before one of its steps, or not at all. Then every old connection
must still answer, new customers must be served, and running the upgrade again
must finish it, still with nobody cut off.

usage: mission.py count PID_FILE FILE [HOW]   upgrade once, write the steps to FILE
       mission.py draw PID_FILE FILE [HOW]    ask /dev/qpu0 at which step to kill
       mission.py given PID_FILE FILE NUMBER [HOW [SECONDS]]   this step, so late
HOW is `now`; or `before`, with the older parts in shield/build-before; or
`cut`, a planted fault: an upgrade that ends a worker process of nginx.
"""
import json
import os
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHIELD = next(path for path in (HERE.parent / "shield", HERE.parents[1] / "shield") if path.exists())
sys.path[:0] = [str(HERE), str(SHIELD)]
import shield  # noqa: E402
import steps  # noqa: E402
from nginx import Refused, Server  # noqa: E402
from probe import NEW, NoAnswer, chosen  # noqa: E402
from trial import Client, as_new_client  # noqa: E402

EACH, MOST = 4, 400                       # old connections to hold on each worker
NEW_CUSTOMERS = 8
LOST = (OSError, HTTPException, NoAnswer, Refused)


def python(script, *words):
    # -B: a saved copy of compiled code would be a step in one run and not in the next.
    return [sys.executable, "-B", str(script), *map(str, words)]


def tries(call, things):
    """How many of the calls gave True. A lost connection gives an error."""
    def one(thing):
        try:
            return call(thing)
        except LOST:
            return False
    with ThreadPoolExecutor(8) as pool:
        return sum(pool.map(one, things))


def sockets(pid):
    found = set()
    for fd in Path(f"/proc/{pid}/fd").iterdir():
        try:
            found.add(os.readlink(fd))
        except FileNotFoundError:         # closed while we looked
            pass
    return {name for name in found if name.startswith("socket:")}


class Customers:
    """Connections from before the upgrade, some on every worker process."""

    def __init__(self, server):
        self.address = shield.tls_ports(server)[0][0]
        self.page, self.old = Client(self.address).fetch(), []
        held = {worker: 0 for worker in server.processes()[1:]}
        while min(held.values()) < EACH:
            if len(self.old) == MOST:
                raise SystemExit(f"nginx does not share its connections out: {held}")
            before = {worker: sockets(worker) for worker in held}
            self.old.append(Client(self.address))
            for worker in held:
                held[worker] += bool(sockets(worker) - before[worker])

    def cut_off(self):
        """What is wrong for customers, in words. Empty when nothing is."""
        good = tries(lambda client: client.fetch() == self.page, self.old)
        came = tries(lambda _: Client(self.address).fetch() == self.page, range(NEW_CUSTOMERS))
        wrong = []
        if good < len(self.old):
            wrong.append(f"{len(self.old) - good} of {len(self.old)} old connections cut off")
        if came < NEW_CUSTOMERS:
            wrong.append(f"{NEW_CUSTOMERS - came} of {NEW_CUSTOMERS} new customers not served")
        return wrong


def command(how, master):
    if how == "cut":
        return python(HERE / "cut.py", "apply", "--pid", master)
    build = {"now": "build", "before": "build-before"}[how]
    return python(SHIELD / "shield.py", "apply", "--pid", master, "--build", SHIELD / build)


def upgrade(master, how, kill_at=None, late=0):
    """The steps of one upgrade, and its exit code. It may be killed."""
    names = {pid: f"worker {n}" if n else "master"
             for n, pid in enumerate(Server(master).processes())}
    return steps.run(command(how, master), names, kill_at, late, stdout=subprocess.DEVNULL)


def again(customers, master, how):
    """Runs the upgrade once more, to its end. What is wrong then."""
    done = subprocess.run(command("now" if how == "cut" else how, master),
                          capture_output=True, text=True)
    if done.returncode:
        reply = done.stdout.strip() or done.stderr.strip()[-200:]
        return [f"the upgrade cannot be run again: {reply}"]
    try:
        if {chosen(customers.address) for _ in range(NEW_CUSTOMERS)} != {NEW}:
            return ["still not quantum-safe after a second upgrade"]
        if as_new_client(Server(master), customers.address) != customers.page:
            return ["a quantum-safe customer got a wrong answer"]
    except LOST as error:
        return [f"a quantum-safe customer was not served: {error}"]
    return [f"after a second upgrade, {problem}" for problem in customers.cut_off()]


def future(customers, master, known, number, how, late=0):
    """Kills the upgrade before step `number`; 0 lets it end. (passed, note)."""
    done, code = upgrade(master, how, number or None, late)
    what = f"killed before step {number}, {known[number - 1]}" if number else "not killed"
    # A future that is not the one asked for must not get a verdict.
    if done != known[:number or None] or code != (-signal.SIGKILL if number else 0):
        raise SystemExit(f"{what}: the upgrade took other steps, or ended with {code}: {done}")
    wrong = customers.cut_off() or again(customers, master, how)
    return not wrong, f"{what}: {'; '.join(wrong) or 'nobody cut off'}"


def main(what, *words):
    master, file, more = int(Path(words[0]).read_text()), Path(words[1]), list(words[2:])
    number = int(more.pop(0)) if what == "given" else None
    how, late = (more + ["now", "0"][len(more):])[:2]
    if what == "count":
        done, code = upgrade(master, how)
        if code:
            raise SystemExit(f"the upgrade ended with {code}")
        file.write_text(json.dumps(done, indent=0) + "\n")
        return
    known, customers = json.loads(file.read_text()), Customers(Server(master))
    if what == "given":
        print(json.dumps(future(customers, master, known, number, how, float(late))))
        return
    from qpu import Qpu                   # only in a machine with the device
    qpu = Qpu()
    (number,) = qpu.draw("kill")
    qpu.verdict(*future(customers, master, known, number, how))


if __name__ == "__main__":
    main(*sys.argv[1:])
