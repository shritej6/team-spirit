"""Where a trial runs: the cluster with its machines, and how each thing there is killed.

Place has what all clusters share, through the command `vx`. OneServer is the cluster of
demo/hold/cluster.sh, TwoServers that of servers.sh. Both live inside one GitHub runner.
The practice cluster of the tests has a place of its own, in tests/practice.py.

Power off, cut and freeze are done by lose.sh, which owns the two servers.
"""
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

import record

HERE = Path(__file__).resolve().parent
LETTERS = "abcd"
NEXT = {"a": "b", "b": "c"}        # who asks whom. Nobody asks d
OUTSIDE = "acd"                    # the client outside reaches these
LISTED = ("machine", "disk", "point", "network", "port")
PORT = 8000
# The program in a copy loads its new version, in memory and in its file.
CHANGE = ("python3", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/to', b'{\"v\": 2}', 110).read()")
# The same, and before it a call to a machine at ADDRESS. The program goes on without an answer.
CALL = ("python3", "-c", "import socket, sys\ntry: socket.create_connection((sys.argv[1], 8000), 2).close()\n"
        "except OSError: pass\n" + CHANGE[2])
MONITORS = ("for p in $(pgrep -x virtax-vmm); do sudo find /proc/$p/fd -ignore_readdir_race "
            "-lname anon_inode:kvm-vm 2>/dev/null | head -n 1; done | wc -l")
# Stops the worker program, and ends with 0 only when each of its threads stands still.
STOP = ("p=$(systemctl show -p MainPID --value virtax-worker); sudo kill -STOP $p; for i in $(seq 50); do "
        "sudo cat /proc/$p/task/*/stat | sed 's/.*) //' | grep -qv ^T || exit 0; sleep 0.02; done; exit 1")
GO_ON = "sudo kill -CONT $(systemctl show -p MainPID --value virtax-worker)"


class Broken(RuntimeError):
    """The test itself did not work. It says nothing about the change."""


def run(words, seconds=120):
    """Runs a command and returns what it prints. Broken when it fails."""
    try:
        done = subprocess.run(words, capture_output=True, text=True, timeout=seconds, check=False,
                              stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as error:
        raise Broken(f"{' '.join(words[:3])} did not end in {seconds} s") from error
    if done.returncode:
        raise Broken(f"{' '.join(words[:3])} ended with {done.returncode}: {(done.stderr or done.stdout).strip()[-400:]}")
    return done.stdout


class Place:
    shape = "1 server"
    client = ()                    # words before the command of the client outside
    change = CHANGE
    settles = 30                   # seconds in which Virtax may remove what it no longer needs
    limit = 30                     # seconds: Virtax cancels a change that is not decided by then
    deadline = 120                 # seconds from the begin until a change must have ended

    def __init__(self, options):
        self.name, self.options = os.environ.get("VX", "vx"), options
        self.caller = self.base = None
        # Nothing is removed or judged to be left over while there is no first list.
        self.name_of_trial, self.before, self.made = None, None, set()

    def vx(self, *words, seconds=120):
        return run([self.name, *words], seconds)

    def ask(self, *words, seconds=120):
        """A command of `vx`, with its answer as JSON."""
        return json.loads(self.vx(*words[:2], "--json", *words[2:], seconds=seconds))

    def status(self, change):
        """What `vx change status` prints. Its exit code says whether the change is done, and
        so it is no error here. {} when there was no answer. The copies that it names are ours."""
        try:
            done = subprocess.run([self.name, "change", "status", change, "--json"], capture_output=True, text=True,
                                  timeout=20, check=False, stdin=subprocess.DEVNULL)
            row = json.loads(done.stdout)
        except (subprocess.TimeoutExpired, ValueError):
            return {}
        row = row if isinstance(row, dict) else {}
        self.made |= {("machine", one["copy"]) for one in row.get("members", []) if one.get("copy")}
        return row

    def listed(self):
        """All that the cluster has: kind and id, with its name."""
        found = {}
        for kind in LISTED:
            for rows in self.ask(kind, "list").values():
                if isinstance(rows, list):
                    found |= {(kind, row["id"]): row.get("name") or "no name" for row in rows}
        return found

    def prepare(self):
        """The disk that every machine starts from. Made once."""
        self.book = Path(self.options.book).read_text(encoding="utf-8")
        self.base = self.ask("disk", "from-image", self.options.image, "--architecture", "x86-64", "--name", "change-base")["id"]
        self.vx("disk", "wait", self.base, seconds=300)

    def on(self, letter, target):
        """Words that choose the server of a machine. None: the cluster chooses."""
        return ()

    def start(self, name, target):
        """Machines a to d on one network, and a public port for those that the client asks."""
        self.name_of_trial, self.before, self.made = name, None, set()
        self.before = self.listed()
        network = self.create("network", "create", "--name", name)["id"]
        machines, doors = {}, {}
        for letter in LETTERS:
            disk = self.create("disk", "copy", self.base, "--name", f"{name}-{letter}")["id"]
            self.vx("disk", "wait", disk)
            # With all machines named, each copy is changed by the caller, and b asks nobody.
            # When c sleeps, the copies call it themselves, and b does not need its answer.
            alone = getattr(self.options, "all_named", False) or getattr(self.options, "asleep", False)
            asks = letter in NEXT and not (letter == "b" and alone)
            peer = ("--env", f"BOOK_PEER={NEXT[letter]}:{PORT}") if asks else ()
            machines[letter] = self.create(
                "machine", "create", disk, "--name", f"{name}-{letter}", "--cpus", "1", "--memory", "256M",
                *self.on(letter, target), "--net", f"eth0={network}", "--known-as", f"eth0={letter}", *peer, "--wait",
                "--", "python3", "-u", "-c", self.book, letter)["id"]
        for letter in OUTSIDE:
            port = self.create("port", "allocate", "ports", "tcp", "--name", f"{name}-{letter}",
                            "--to", f"{machines[letter]}:eth0:{PORT}")
            doors[letter] = f"{port['address'].partition('/')[0]}:{port['port']}"
        return machines, doors

    def put_to_sleep(self, machine):
        """Hibernates machine c. From now on the change calls it by its address."""
        devices = self.ask("machine", "get", machine)["shape"]["devices"]
        address = next(one["address"] for one in devices if one.get("address"))
        self.vx("machine", "hibernate", machine, "--wait")
        if (phase := self.ask("machine", "get", machine).get("phase")) != "hibernated":
            raise Broken(f"machine c should sleep, and it is {phase}")
        self.change = (*CALL, address)

    def wake(self, machine):
        """Wakes machine c for the last look, unless something woke it before."""
        if self.ask("machine", "get", machine).get("phase") == "hibernated":
            self.vx("machine", "wake", machine, "--wait")

    def create(self, kind, *words):
        """Makes one thing, and notes that it is ours."""
        made = self.ask(kind, *words)
        self.made.add((kind, made["id"]))
        return made

    def disks_of(self, machine):
        """The disks that a machine has now. After a change these are those of its copy."""
        devices = self.ask("machine", "get", machine).get("shape", {}).get("devices", [])
        return {("disk", one["disk"]) for one in devices if one.get("disk")}

    def new(self):
        """What came since the trial began, ours or not. Broken when there was no first list."""
        if self.before is None:
            raise Broken("there is no first list of the cluster, so nobody can say what is new")
        return {key: name for key, name in self.listed().items() if key not in self.before}

    def left_over(self, machines):
        """Names of what came since the begin, beside the four machines and what they use. A copy
        and its disks have no name in Virtax. Also a thing of somebody else is told here."""
        new = self.new()
        used = {("machine", machine) for machine in machines.values()}
        for machine in machines.values():
            used |= self.disks_of(machine)
        # Networks and ports of this trial stay. Its first disks may have been swapped away.
        used |= {key for key in self.made if key[0] in ("network", "port")}
        left = [f"{key[0]}: {name}" for key, name in new.items() if key not in used]
        more = sum(int(run([*server, MONITORS] if server else ["sh", "-c", MONITORS])) for server in self.servers())
        more -= sum(key[0] == "machine" for key in self.listed())
        return sorted(left) + ([f"{more} machine monitors more than machines"] if more > 0 else [])

    def stop_outside(self, process):
        """Stops a program of the client outside, by its own number. It runs below `sudo`,
        which hands the signal on to it."""
        if self.client:
            subprocess.run(["sudo", "kill", "-TERM", str(process.pid)], check=False)
        else:
            process.terminate()
        process.wait(10)

    def helped(self):
        """What somebody did to a server so that a known fault does not show. Ubuntu has 2 here.
        With 0 the copy of a machine gets answers to names, which it does not without V1's mend."""
        values = {run([*server, "sysctl", "-n", "net.ipv4.conf.all.rp_filter"]).strip() for server in self.servers()}
        return ["net.ipv4.conf.all.rp_filter=0"] if "0" in values else []

    def build(self):
        """The build that the cluster runs, or None when `vx` does not tell one."""
        found = re.search(r"runs build (\w+)", self.vx("cluster", "version"))
        return found and found[1]

    def rest(self, reset):
        """Before a trial: how often systemd has started the worker again, the most of any server.
        It waits longer after each time, from 2 s up to a minute. `reset` sets that back."""
        most = 0
        for server in self.servers():
            if reset:
                run([*server, "sudo", "systemctl", "reset-failed", "virtax-worker"])
            most = max(most, int(run([*server, "systemctl", "show", "-p", "NRestarts", "--value", "virtax-worker"])))
        if reset and most:
            raise Broken(f"systemd still counts {most} restarts of a worker after the reset")
        return most

    def servers(self):
        """Words that lead to each server that runs machines. None: it is this computer."""
        return [()]

    def clean(self):
        """Removes what this trial made, and nothing else: that a thing is new does not make it
        ours. Returns what is new and still there. Broken, with nothing removed, without a first list."""
        new = self.new()
        ours = self.made | {key for key, name in new.items() if name.startswith(f"{self.name_of_trial}-")}
        for key in list(ours):
            if key[0] == "machine" and key in new:
                ours |= self.disks_of(key[1])
        for kind in ("port", "machine", "point", "disk", "network"):
            for key in new:
                if key[0] == kind and key in ours:
                    self.removed(*key)
        return sorted(f"{key[0]}: {name}" for key, name in self.new().items())

    def removed(self, kind, one):
        """Removes one thing. It may still be in use for a moment, so there are five tries."""
        for attempt in range(5):
            try:
                if kind == "machine":
                    subprocess.run([self.name, "machine", "stop", one, "--force", "--wait"], check=False,
                                   timeout=60, capture_output=True, stdin=subprocess.DEVNULL)
                self.vx(kind, "release" if kind == "port" else "remove", one)
                return True
            except (Broken, subprocess.TimeoutExpired):
                time.sleep(0.5 * attempt)
        return False

    # Killing. Each way returns the name of what it hit, or None when nothing was there.

    def hit(self, kind, target):
        if kind in record.SERVERS:
            return self.lose(kind, target)
        return getattr(self, f"hit_{kind}")(target)

    def hit_caller(self, _):
        """The one who asks, with the `vx` that it runs. The trial sets `caller` when it starts one."""
        if self.caller is None or self.caller.poll() is not None:
            return None
        os.killpg(self.caller.pid, signal.SIGKILL)
        self.caller.wait()
        return "caller"

    def kill_unit(self, unit, server=()):
        """SIGKILL to the main process of a service. systemd starts it again."""
        pid = run([*server, "systemctl", "show", "-p", "MainPID", "--value", unit]).strip()
        if pid in ("", "0"):
            return None
        run([*server, "sudo", "kill", "-KILL", pid])
        return unit.removeprefix("virtax-")

    def hit_worker(self, _):
        return self.kill_unit("virtax-worker")

    def hit_control(self, _):
        return self.kill_unit("virtax-control")

    def hit_ingress(self, _):
        return self.kill_unit("virtax-ingress")


class OneServer(Place):
    client = ("sudo", "ip", "netns", "exec", "ts-client")
    kinds = record.PROGRAMS

    def logs(self):
        """Commands that print the log of each program that writes steps, as it grows."""
        return [["sudo", "journalctl", "-f", "-n", "0", "-o", "short-unix", "-u", "virtax-worker", "-u", "virtax-control"]]


class TwoServers(Place):
    shape = "2 servers"
    client = ("sudo", "ip", "netns", "exec", "ts-client")
    kinds = (*record.PROGRAMS, *record.SERVERS)
    # Virtax's own 30 is too tight here. Two servers inside one runner need 24 s with nothing
    # killed (two7-001), most of it for the first command in each copy. It is the same in each trial.
    limit = 120
    deadline = 240
    there = tuple(("ssh", "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", f"ubuntu@192.168.77.2{number}")
                  for number in (0, 1))

    def start(self, name, target):
        """a and b on different servers, so that each loss takes one member. c and d on the one
        that stays, since d must never be touched, also not by the lab."""
        machines, doors = super().start(name, target)
        self.homes = {letter: self.home(letter, target) for letter in LETTERS}
        self.machines = machines
        return machines, doors

    @staticmethod
    def home(letter, target):
        return {"a": 0, "b": 1}.get(letter, 1 - target)

    def on(self, letter, target):
        return ("--on", f"worker-{self.home(letter, target)}")

    def expected(self):
        """The machines that the change must have: the two that are named, and c, which b asks."""
        return {self.machines[letter] for letter in "abc"}

    def members_on(self, server):
        """The members that this server saves."""
        return {self.machines[letter] for letter in "abc" if self.homes[letter] == server}

    def servers(self):
        return self.there

    def logs(self):
        """A server that was away is read again from the start of the trial: no line is lost
        unless the server lost it, and one that comes twice is kept once."""
        follow = ["sudo", "journalctl", "-f", "-n", "all", "-o", "short-unix", "--since", f"@{int(time.time())}"]
        return [[*follow, "-u", "virtax-control"], *([*server, *follow, "-u", "virtax-worker"] for server in self.there)]

    def hit_worker(self, target):
        return f"worker-{target}" if self.kill_unit("virtax-worker", self.there[target]) else None

    def stop_worker(self, number):
        run([*self.there[number], STOP], seconds=20)

    def go_on(self, number):
        """Lets a stopped worker program run again. One that was not stopped does not notice."""
        run([*self.there[number], GO_ON], seconds=20)

    def lose(self, kind, number):
        """Takes a server away. If its worker program stands still, the server lets it run again
        by itself, after the cut or freeze has begun: lose.sh waits for a healthy worker."""
        begun = time.monotonic()
        if kind != "power":
            run([*self.there[number], f"sudo systemd-run --quiet --on-active=6 --timer-property=AccuracySec=0.1 sh -c '{GO_ON}'"], seconds=20)
        run([str(HERE / "lose.sh"), kind, str(number), "off"], seconds=60)
        if kind != "power" and time.monotonic() - begun > 5:
            self.undo(kind, number)
            raise Broken("the server was lost too late: its worker program may have run before")
        return f"worker-{number}"

    def undo(self, kind, number):
        """Gives the server back, and waits until it is healthy."""
        run([str(HERE / "lose.sh"), kind, str(number), "on"], seconds=240)


PLACES = {"one": OneServer, "two": TwoServers}
