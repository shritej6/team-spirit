"""If the upgrade to quantum-safe encryption is killed at any step, is a
customer cut off?

Customers hold connections to a running nginx. The shield upgrades it, and is
killed just before one of its steps, or not at all. Then every old connection
must still answer, new customers must be served, and running the upgrade again
must finish it, still with nobody cut off.

"Answers" means the page from before the upgrade, over the same connection: a
client that connected again, a wrong page and no answer are told apart. nginx's
main process is looked at too, because its workers can go on without it.

usage: mission.py count PID_FILE FILE [HOW]   upgrade once, write the steps to FILE
       mission.py draw PID_FILE FILE [HOW]    ask /dev/qpu0 at which step to kill
       mission.py given PID_FILE FILE NUMBER [HOW [SECONDS]]   this step, so late
HOW is `now`; or `before`, with the older parts in shield/build-before; or
`cut`, a planted fault: an upgrade that ends a worker process of nginx.
"""
import json
import os
import re
import signal
import subprocess
import sys
from collections import Counter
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
PATIENCE = 45                             # seconds for the second upgrade, which takes about one
LOST = (OSError, HTTPException, NoAnswer, Refused)
GOOD, WRONG_PAGE, AGAIN, CUT = "good", "wrong page", "connected again", "cut off"


def python(script, *words):
    # -B: a saved copy of compiled code would be a step in one run and not in the next.
    return [sys.executable, "-B", str(script), *map(str, words)]


def ask(client, page, port=None):
    """One request, and what the customer sees. `port` is the client's own, from
    when it connected: another one now means another connection."""
    try:
        came = client.fetch()
    except LOST:
        return CUT
    if port not in (None, client.socket.getsockname()[1]):
        return AGAIN
    return GOOD if came == page else WRONG_PAGE


def ask_new(address, page):
    """What a new customer sees."""
    try:
        client = Client(address)
    except LOST:
        return CUT
    with client.socket:
        return ask(client, page)


def together(call, things):
    """How often each result came, for calls made at the same time."""
    with ThreadPoolExecutor(8) as pool:
        return Counter(pool.map(call, things))


def over(status):
    """Whether /proc/PID/status is of a process that has ended, even if nobody has
    collected it yet. One that crashed still sleeps or runs, by its state, until Linux
    has handed its memory to the crash reporter. That can take longer than our check.
    After that it has no memory any more, and for a moment still looks alive."""
    return not re.search(r"^VmSize:", status, re.MULTILINE) \
        or re.search(r"^State:\s+[ZX]|^CoreDumping:\s+1", status, re.MULTILINE) is not None


def alive(pid):
    try:
        return not over(Path(f"/proc/{pid}/status").read_text())
    except (FileNotFoundError, ProcessLookupError):
        return False


def sockets(pid):
    """The sockets that a process holds now, by the names that Linux gives them."""
    found = set()
    for fd in Path(f"/proc/{pid}/fd").iterdir():
        try:
            found.add(os.readlink(fd))
        except FileNotFoundError:         # closed while we looked
            pass
    return {name for name in found if name.startswith("socket:")}


class Customers:
    """Connections from before the upgrade, some on every worker process.
    demo/same uses `old` too, and counts every request: making one of these asks
    for the page once, and no more."""

    def __init__(self, server, connect=Client):
        self.address, self.master = shield.tls_ports(server)[0][0], server.master
        self.page, self.old, self.ports = Client(self.address).fetch(), [], []
        held = {worker: 0 for worker in server.processes()[1:]}
        while min(held.values()) < EACH:
            if len(self.old) == MOST:
                raise SystemExit(f"nginx does not share its connections out: {held}")
            before = {worker: sockets(worker) for worker in held}
            client = connect(self.address)
            self.old.append(client)
            self.ports.append(client.socket.getsockname()[1])
            for worker in held:
                held[worker] += bool(sockets(worker) - before[worker])
        self.before, self.after, self.newly = Counter(), Counter(), Counter()
        self.served = 0                   # pages in the last look

    def ask_before(self):
        """Every connection gets an answer before the upgrade begins."""
        self.before = self._ask_old()
        if self.before[GOOD] != len(self.old):
            raise SystemExit(f"nginx did not answer before the upgrade: {dict(self.before)}")

    def _ask_old(self):
        return together(lambda one: ask(one[0], self.page, one[1]), zip(self.old, self.ports))

    def cut_off(self):
        """What is wrong for customers, in words. Empty when nothing is."""
        old, every = self._ask_old(), len(self.old)
        new = together(lambda _: ask_new(self.address, self.page), range(NEW_CUSTOMERS))
        self.after, self.newly = self.after + old, self.newly + new
        self.served = old[GOOD] + new[GOOD]
        found = [(old[CUT], every, "old connections cut off"),
                 (old[AGAIN], every, "old customers had to connect again"),
                 (old[WRONG_PAGE], every, "old connections got a wrong page"),
                 (new[CUT], NEW_CUSTOMERS, "new customers not served"),
                 (new[WRONG_PAGE], NEW_CUSTOMERS, "new customers got a wrong page")]
        return [f"{count} of {all_} {what}" for count, all_, what in found if count]

    def main_process(self):
        """A page can still come when nginx's main process is dead: its workers go
        on. Nobody starts a new one when they end, so this is a failure too."""
        if alive(self.master):
            return []
        return ["nginx's main process is dead" + (", and its workers still serve pages" if self.served else "")]

    def counts(self):
        """The requests behind the verdict."""
        before = f"{self.before[GOOD]} requests answered before the upgrade, " if self.before else ""
        return (f"old connections: {before}{self.after[GOOD]} of {self.after.total()} after; "
                f"new customers: {self.newly[GOOD]} of {self.newly.total()} served")


def command(how, master):
    """The command of one upgrade. An unknown `how` is a KeyError."""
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
    try:
        done = subprocess.run(command("now" if how == "cut" else how, master),
                              capture_output=True, text=True, timeout=PATIENCE)
    except subprocess.TimeoutExpired:
        return [f"the upgrade cannot be run again: it does not end in {PATIENCE} s"]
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
    wrong += customers.main_process()
    return not wrong, f"{what}: {'; '.join(wrong) or 'nobody cut off'} ({customers.counts()})"


def main(what, *words):
    """Does what the usage says. Without a verdict it ends with the reason."""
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
    customers.ask_before()
    if what == "given":
        print(json.dumps(future(customers, master, known, number, how, float(late))))
        return
    from qpu import Qpu                   # only in a machine with the device
    qpu = Qpu()
    (number,) = qpu.draw("kill")
    qpu.verdict(*future(customers, master, known, number, how))


if __name__ == "__main__":
    main(*sys.argv[1:])
