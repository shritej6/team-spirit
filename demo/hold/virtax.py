"""What the tests of a hold share: Virtax's command line, a machine, and the client outside."""
import concurrent.futures
import json
import subprocess
import time
from pathlib import Path

CODE = (Path(__file__).resolve().parent / "guest.py").read_text()
OUTSIDE = ["sudo", "ip", "netns", "exec", "ts-client"]


class Broken(Exception):
    """No verdict: the test itself did not work."""


def vx(*words, patience=300):
    """Runs `vx` with these words, and returns what it prints."""
    done = subprocess.run(["vx", *words], capture_output=True, text=True, timeout=patience, check=False)
    if done.returncode:
        raise Broken(f"vx {' '.join(words[:2])} ended with {done.returncode}: {(done.stderr or done.stdout).strip()[-500:]}")
    return done.stdout


def ask(*words):
    """The same, with the answer as JSON."""
    return json.loads(vx(*words[:2], "--json", *words[2:]))


def timed(what, *words):
    """Runs a step. Returns when it began and ended, by the clock that the client uses too."""
    begun = time.time()
    result = what(*words)
    return {"from": round(begun, 3), "to": round(time.time(), 3), "s": round(time.time() - begun, 3)}, result


def both(what, *lists):
    """Runs a step for several machines at one time. Returns their results in order."""
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        return list(pool.map(what, *lists))


def status(machine, *whole):
    """What the program in the machine knows."""
    return json.loads(vx("machine", "exec", machine, "--no-terminal", "--", "python3", "-c", CODE, "status", *whole))


def visit(machine, name):
    """A machine looks another one up by its name, and asks it once. How that went."""
    return json.loads(vx("machine", "exec", machine, "--no-terminal", "--", "python3", "-c", CODE, "visit", name))


def until(what, seconds, why):
    """Waits for something true, and returns it."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if found := what():
                return found
        except Broken:
            pass
        time.sleep(0.1)
    raise Broken(f"after {seconds} s: {why}")


def address(machine):
    """The machine's address inside the cluster."""
    nets = [one for one in ask("machine", "get", machine)["shape"]["devices"] if one.get("kind") == "net"]
    return nets[0]["address"].partition("/")[0]


def start(name, image_disk, network, mib, *neighbour):
    """A machine with the guest's program. MIB of its memory are written."""
    disk = ask("disk", "copy", image_disk, "--name", name)["id"]
    vx("disk", "wait", disk)
    machine = ask("machine", "create", disk, "--name", name, "--cpus", "1", "--memory", f"{mib + 512}M",
                  "--net", f"eth0={network}", "--wait", "--", "python3", "-c", CODE, str(mib), *neighbour)["id"]
    until(lambda: status(machine), 120, "the program in the machine does not answer")
    return machine


def boot_disk(image, name="hold-base"):
    """A disk from an image."""
    disk = ask("disk", "from-image", image, "--architecture", "x86-64", "--name", name)["id"]
    vx("disk", "wait", disk)
    return disk


def phase(machine):
    """What Virtax calls the machine's state now."""
    return ask("machine", "get", machine)["phase"]


def pool():
    """What Virtax says of the pool, and the room that its file takes on this disk."""
    file = subprocess.run(["sudo", "du", "-B1", "/var/lib/virtax/pool.img"], capture_output=True, text=True, check=False)
    return {"virtax": ask("cluster", "pool"), "file_bytes": int(file.stdout.split()[0]) if file.stdout else None}


class Client:
    """The client outside, and the packets on its card."""

    def __init__(self, out, machine):
        port = ask("port", "allocate", "ports", "tcp", "--to", f"{machine}:eth0:7000")
        self.out, self.port = out, port["id"]
        where = [port["address"].partition("/")[0], str(port["port"])]
        self._packets = open(out / "packets.txt", "w", encoding="utf-8")
        self._tcpdump = subprocess.Popen([*OUTSIDE, "tcpdump", "-ttnl", "-i", "eth0", "tcp or icmp"],
                                         stdout=self._packets, stderr=subprocess.DEVNULL)
        here = Path(__file__).resolve().parent / "client.py"
        self._client = subprocess.Popen([*OUTSIDE, "python3", "-B", str(here), *where, str(out)])
        until(lambda: self.last("ask", "got", 20), 30, "the client gets no answers")

    def book(self):
        """All that the client wrote down so far. Nothing, before it has started."""
        if not (self.out / "client.jsonl").exists():
            return []
        text = (self.out / "client.jsonl").read_text(encoding="utf-8")
        return [json.loads(line) for line in text[: text.rfind("\n") + 1].splitlines()]

    def last(self, line, what, least):
        """Whether this connection has this many lines of a kind."""
        return sum(one["line"] == line and one["what"] == what for one in self.book()) >= least

    def sockets(self):
        """What Linux says of the client's connections: the timers, and what waits."""
        return subprocess.run([*OUTSIDE, "ss", "-tinoH"], capture_output=True, text=True, check=False).stdout

    def stop(self):
        """Ends the client, and gives back the public port."""
        (self.out / "stop").touch()
        self._client.wait(30)
        subprocess.run(["sudo", "pkill", "tcpdump"], check=False)
        self._tcpdump.wait(10)
        self._packets.close()
        vx("port", "release", self.port)
