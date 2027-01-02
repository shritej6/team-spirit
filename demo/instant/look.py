"""What a half-done upgrade looks like from outside: who is held and by whom,
where each process is, and which files are there. Looked at before the machine
is saved, and again in every copy: the two must be equal."""
import hashlib
import json
import threading
import time
from pathlib import Path

HOME = Path("/var/lib/qshield")
MODE = slice(4, 8)                        # of the control file: 1 is switched on


def short_hash(data):
    """Twelve characters of the SHA-256: enough to see that two things are equal."""
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()[:12]


def process(pid):
    """State, what it is doing, who holds it, and the signals that it blocks.
    `doing` is the system call with its arguments, the stack pointer and the
    place in the code; call -1 is none."""
    try:
        status = dict(line.split(":\t", 1) for line in Path(f"/proc/{pid}/status").read_text().splitlines()
                      if ":\t" in line)
        doing = Path(f"/proc/{pid}/syscall").read_text().strip()
    except (FileNotFoundError, ProcessLookupError):
        return None
    return {"state": status["State"][0], "held_by": int(status["TracerPid"]),
            "doing": doing, "blocks": status["SigBlk"]}


def files():
    """Every file of the shield: its name without the process number, its size and contents."""
    found = {}
    for path in sorted(HOME.rglob("*")):
        if path.is_file():
            data = path.read_bytes()
            found["/".join(path.relative_to(HOME).parts[1:])] = f"{len(data)} {short_hash(data)}"
    return found


def loaded(pid):
    """Whether the agent is in this process. None when it has ended."""
    try:
        return "/agent.so" in Path(f"/proc/{pid}/maps").read_text()
    except (FileNotFoundError, ProcessLookupError):
        return None


def switched_on():
    """Whether a control file of the shield says that the upgrade is on."""
    return any(path.read_bytes()[MODE] == b"\1\0\0\0" for path in HOME.glob("*/*/control"))


def look(nginx, upgrade):
    """`nginx` and `upgrade` are process numbers: the main process and its
    workers, and what the upgrade started."""
    return {"nginx": [process(pid) for pid in nginx], "upgrade": [process(pid) for pid in sorted(upgrade)],
            "agent_in": [loaded(pid) for pid in nginx], "on": switched_on(), "files": files()}


def at_rest(nginx, upgrade):
    """What is there once nothing moves any more. Only one process is held: a
    program that it just started, or nginx running our call, still goes on."""
    until, last = time.monotonic() + 5, None
    while (now := look(nginx, upgrade)) != last or any(one and one["state"] == "R" for one in now["nginx"] + now["upgrade"]):
        if time.monotonic() > until:
            raise SystemExit("the half-done upgrade does not come to rest")
        last = now
        time.sleep(0.02)
    return now


def dumping(pid):
    """Whether it has crashed and the kernel is still writing its memory down.
    Until that ends it looks alive. None when it has ended."""
    try:
        return "CoreDumping:\t1" in Path(f"/proc/{pid}/status").read_text()
    except (FileNotFoundError, ProcessLookupError):
        return None


class Crash:
    """Notes when a process crashed and when it was gone, in seconds from now."""

    def __init__(self, pid):
        self._pid, self._began, self.seen, self.gone = pid, time.monotonic(), None, None
        self._over = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)
        self._thread.start()

    def now(self):
        """Seconds since the watch began, which is just after the kill."""
        return round(time.monotonic() - self._began, 3)

    def _watch(self):
        """Looks every 5 ms, until the process is gone or the watch is over."""
        while not self._over.wait(0.005):
            state = dumping(self._pid)
            if state and self.seen is None:
                self.seen = self.now()
            if state is None:
                self.gone = self.now()
                return

    def facts(self):
        """Called when the verdict is ready. `hidden`: it has crashed, and still
        looks alive. Then its end is waited for."""
        ready, hidden = self.now(), bool(dumping(self._pid))
        if hidden:
            self._thread.join(20)
        self._over.set()
        self._thread.join()
        return {"hidden": hidden, "seen": self.seen, "gone": self.gone, "verdict": ready}


def differences(before, after):
    """The names of the parts that are not the same in both looks."""
    return [name for name in before if before[name] != after[name]]


def whole(state):
    """One word for all of it: equal words, equal states."""
    return short_hash(json.dumps(state, sort_keys=True))


def small(state):
    """The part of it that goes in a verdict, which holds 4,096 bytes."""
    return {"nginx": [one and f"{one['state']} held by {one['held_by']}: {one['doing']}" for one in state["nginx"]],
            "upgrade": [one and f"{one['state']} held by {one['held_by']}: {' '.join(one['doing'].split()[:1])}"
                        for one in state["upgrade"]],
            "agent_in": state["agent_in"], "on": state["on"], "files": len(state["files"])}


def ending(nginx):
    """What an upgrade leaves: compared with one that nobody held or saved."""
    return {"agent_in": [loaded(pid) for pid in nginx], "on": switched_on(), "files": short_hash(json.dumps(files()))}
