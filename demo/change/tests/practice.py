"""The trials on a practice cluster, with no machine: Venkata's fake_vx.py is the `vx`.

There a machine is a folder, and a call moves the change on. This file adds what a trial needs
beside the command: a door, where the client outside asks the machines, and ways to hit
things. The door answers only while machines run, under the lock of the fake, as if memory
and disk were the files of the folder. It shows that the trials work. It proves nothing
about Virtax.

PRACTICE_LIE=R1...R9 makes the door, or the list of what is left, break one rule on
purpose, so that the record must show it.

usage: practice.py FOLDER [words of trial.py]
       practice.py door CLUSTER | practice.py steps CLUSTER | practice.py to LETTER (for itself)
"""
import fcntl
import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import borrowed  # noqa: E402
import place  # noqa: E402
import record  # noqa: E402
import trial  # noqa: E402

LIE = os.environ.get("PRACTICE_LIE", "")
# What the entries of the fake's log are called in the log of Virtax's programs.
STEPS = {"CopyChange": ("held", "saved", "copied"), "JoinChange": ("joined",), "Saved": ("closed",),
         "OpenMember": ("ticket", "opened"), "TakeOver": ("taken",)}


class Cluster:
    """The state of the fake, read under its own lock."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def __enter__(self):
        self.lock = open(self.folder / "lock", "w", encoding="utf-8")
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.things = json.loads((self.folder / "things").read_text())
        return self

    def __exit__(self, *_):
        self.lock.close()

    def machine(self, letter):
        """The machine, its state file and what is in it. None while it does not answer."""
        found = next(one for one in self.things["machines"].values() if one["name"].endswith(f"-{letter}"))
        if found["state"] != "running" or self.things["servers"][found["on"]]["silent"]:
            return None
        path = self.folder / found["files"] / "state.json"
        return path, json.loads(path.read_text())


class Door(BaseHTTPRequestHandler):
    """Machine a, c or d, by the port. A machine that does not run makes the caller wait."""
    protocol_version = "HTTP/1.1"
    lied, news = set(), []
    asked = 0                            # requests on this connection

    def answer(self, body):
        letter, self.came = self.server.letter, time.monotonic()
        self.asked += 1
        while True:
            with Cluster(self.server.cluster) as cluster:
                found = {one: cluster.machine(one) for one in ("ab" if letter == "a" else letter)}
                if all(found.values()):
                    return self.both(found, body) if letter == "a" else self.single(found[letter])
            time.sleep(0.01)

    def single(self, found):
        path, state = found
        state["seq"] += 1
        path.write_text(json.dumps(state))
        return {"v": 2 if LIE == "R9" and self.server.letter == "d" else state["v"], "life": state["life"], "seq": state["seq"]}

    def both(self, found, body):
        for path, state in found.values():
            state["seq"] += 1
            if body and body["n"] not in state["ids"]:
                state["ids"].append(body["n"])
            path.write_text(json.dumps(state))
        a, b = found["a"][1], found["b"][1]
        said = {"va": a["v"], "vb": b["v"], "life": a["life"], "seq": a["seq"], "life_b": b["life"], "seq_b": b["seq"]}
        return self.lie(said | ({} if body else {"a": a["ids"], "b": b["ids"]}))

    def lie(self, said):
        """Breaks the rule that PRACTICE_LIE names, and no other when that is possible."""
        new = said["va"] == 2
        # A request that came clearly after the first new answer had left.
        later = bool(self.news) and self.came > self.news[0][0] + 0.05 and not self.lied
        if new:
            self.news.append((time.monotonic(), said["seq"], said["seq_b"]))
        if LIE == "R1" and "a" in said:
            said["a"] = said["a"][1:]
        elif LIE == "R2" and new and "a" in said:
            said["vb"] = 1
        elif LIE == "R3" and later or LIE == "R6" and "a" in said:
            self.lied.add(LIE)
            said |= {"va": 1, "vb": 1}
        elif LIE == "R4" and later:
            self.lied.add(LIE)
            said |= {"seq": self.news[0][1], "seq_b": self.news[0][2]}
        elif LIE == "R7" and new:
            said["life"] = "another"
        return said

    def reply(self, body):
        said = json.dumps(self.answer(body))
        if LIE == "R5" and self.news and self.asked > 2 and not self.lied:   # a connection from before
            self.lied.add("R5")
            self.close_connection = True          # the connection ends without an answer
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(said)))
        self.end_headers()
        self.wfile.write(said.encode())

    def do_GET(self):
        self.reply(None)

    def do_POST(self):
        self.reply(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

    def log_message(self, *_):
        """Says nothing: the client keeps the record."""


class Doors(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        """A caller that hangs up is no fault of the door. Anything else is told."""
        if not isinstance(sys.exception(), (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


def doors(cluster):
    """Serves a, c and d, and prints their ports."""
    ports = []
    for letter in place.OUTSIDE:
        server = Doors(("127.0.0.1", 0), Door)
        server.letter, server.cluster = letter, cluster
        threading.Thread(target=server.serve_forever, daemon=True).start()
        ports.append(f"127.0.0.1:{server.server_port}")
    print(" ".join(ports), flush=True)
    signal.pause()


def follow(cluster):
    """Prints the entries of the log as the steps that Virtax's programs will log."""
    told = 0
    while True:
        with Cluster(cluster) as now:
            log, changes = now.things["log"], now.things["changes"]
        for entry in log[told:]:
            for step in STEPS.get(entry["entry"], ()):
                print(f"change step={step} id={entry['id']} member={entry['machine']}", flush=True)
            if entry["entry"] in ("AbortChange", "EndChange"):
                side = " side=old" if entry["entry"] == "AbortChange" else ""
                for member in changes[entry["id"]]["members"]:
                    print(f"change step={'decided' if side else 'ended'} id={entry['id']} member={member['machine']}{side}", flush=True)
        told = len(log)
        time.sleep(0.01)


def to_new(letters):
    """Runs in the folder of a copy. b also reaches c, which nobody named."""
    state = json.loads(Path("state.json").read_text())
    Path("state.json").write_text(json.dumps(state | {"v": 2}))
    with Cluster(os.environ["FAKE_CHANGE"]) as now:
        names = {one["id"]: one["name"] for one in now.things["machines"].values()}
    me = names[os.environ["FAKE_FROM"]]
    if me.endswith("-b"):
        words = [os.environ["VX"], "call", me[:-1] + "c", "--", *Practice.change]
        sys.exit(subprocess.run(words, check=False).returncode)


class Practice(place.Place):
    """Two servers that are names. A server that is lost says nothing, and comes back."""
    shape = "fake"
    kinds = (*record.PROGRAMS, *record.SERVERS)
    change = (sys.executable, "-B", str(Path(__file__).resolve()), "to", "new")
    settles, deadline = 1, 40

    def prepare(self):
        self.folder = None

    def start(self, name, target):
        self.folder = self.options.folder / f"cluster-{name}"
        self.folder.mkdir()
        os.environ["FAKE_CHANGE"], os.environ["VX"] = str(self.folder.resolve()), self.name
        machines = {}
        self.homes = {"a": 0, "b": 1, "c": 1 - target, "d": 1 - target}
        for letter, home in self.homes.items():
            made = json.loads(self.vx("machine", "boot", f"{name}-{letter}", "--on", f"worker-{home}"))
            machines[letter] = made["id"]
            state = {"life": uuid.uuid4().hex[:8], "seq": 0, "v": 1, "ids": []}
            (self.folder / made["files"] / "state.json").write_text(json.dumps(state))
        self.machines = machines
        self.door = subprocess.Popen([*self.change[:-2], "door", str(self.folder)], stdout=subprocess.PIPE, text=True)
        return machines, dict(zip(place.OUTSIDE, self.door.stdout.readline().split(), strict=True))

    def expected(self):
        return {self.machines[letter] for letter in "abc"}

    def members_on(self, server):
        return {self.machines[letter] for letter in "abc" if self.homes[letter] == server}

    def logs(self):
        return [[*self.change[:-2], "steps", str(self.folder)]]

    def build(self):
        return "practice"

    def rest(self, reset):
        return 0                                # no systemd here

    def helped(self):
        return [os.environ["PRACTICE_HELP"]] if "PRACTICE_HELP" in os.environ else []

    def left_over(self, machines):
        with Cluster(self.folder) as now:
            left = [f"change: {one['state']}" for one in now.things["changes"].values() if not one["ended"]]
            left += [f"machine: {one['name']}" for one in now.things["machines"].values() if one["id"] not in machines.values()]
        return left + (["machine: a copy"] if LIE == "R8" else [])

    def clean(self):
        self.door.kill()
        self.door.wait()
        return []

    def silence(self, server, seconds):
        """A program that is killed, and that systemd starts again after this time."""
        self.vx("server", "lose", server)
        time.sleep(seconds)
        self.vx("server", "back", server)
        return server

    def hit_worker(self, target):
        return self.silence(f"worker-{target}", 0.2)

    def hit_ingress(self, _):
        return self.silence("ingress-0", 0.2)

    def hit_control(self, _):
        with Cluster(self.folder):              # nobody can write to the log
            time.sleep(0.2)
        return "control"

    def stop_worker(self, number):
        self.vx("server", "lose", f"worker-{number}")

    def go_on(self, number):
        self.vx("server", "back", f"worker-{number}")

    def lose(self, kind, number):
        self.stop_worker(number)
        return f"worker-{number}"

    def undo(self, kind, number):
        self.go_on(number)


if __name__ == "__main__":
    if sys.argv[1:2] in (["door"], ["steps"], ["to"]):
        {"door": doors, "steps": follow, "to": to_new}[sys.argv[1]](sys.argv[2])
    else:
        os.environ.setdefault("VX", str(borrowed.part("demo/change/fake_vx.py")))
        trial.kill.AWAY = (1.0, 2.0)
        sys.exit(trial.main(["--client", str(HERE / "small_client.py"), *sys.argv[1:], "--place", "practice"],
                            {"practice": Practice}))
