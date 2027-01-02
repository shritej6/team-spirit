"""Ripple on real machines: a machine that a copy reaches joins the change, or the change is
given up. Each machine runs a small program that keeps a version and a number of its life in
memory, and passes a new version on to the next machine.

usage: ripple.py joins|chain|asleep|ignored IMAGE [ROUNDS]
  joins    ROUNDS times (30): a is changed and reaches b, which nobody named. Both change, and
           d of the same network is left alone: it always runs, and never stands still
  chain    ten machines that reach each other in a row: the change is given up at eight, and
           all ten go on as they were
  asleep   a reaches b, which is hibernated: the change is given up at once, and never commits
  ignored  for programs that were built to ignore what a copy reached: the change must time
           out and be cancelled, however often its caller asks for the commit
Prints one line of JSON for each round. Exit code 0 when every round came out as it must.
"""
import json
import os
import subprocess
import sys
import threading
import time

PORT, MOST = 8000, 8
STILL = 1.0                        # seconds: hibernation takes longer than any pause of d may
# In each machine. `gap` is the longest time in which its clock thread did not run.
PROGRAM = """
import http.server, json, os, threading, time, urllib.request, uuid
state = {"v": 1, "life": uuid.uuid4().hex, "gap": 0.0}
def clock():
    last = time.time()
    while True:
        time.sleep(0.02); now = time.time()
        state["gap"] = max(state["gap"], now - last); last = now
class Door(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/fresh": state["gap"] = 0.0
        self.say(state)
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if peer := os.environ.get("PEER"):
            urllib.request.urlopen("http://" + peer + ":8000/to", body, 100).read()
        state["v"] = json.loads(body); self.say(state)
    def say(self, what):
        what = json.dumps(what).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(what))); self.end_headers()
        self.wfile.write(what)
    def log_message(self, *_): pass
threading.Thread(target=clock, daemon=True).start()
http.server.ThreadingHTTPServer(("", 8000), Door).serve_forever()
"""
ASK = ("import sys, urllib.request as r; "
       "print(r.urlopen('http://127.0.0.1:8000' + sys.argv[1], *[a.encode() for a in sys.argv[2:]], timeout=100).read().decode())")

WHERE = ("import json, socket; s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); "
         "s.connect(('10.64.0.1', 53)); print(json.dumps({'at': s.getsockname()[0]}))")
CALL = "import socket, sys; socket.create_connection((sys.argv[1], 8000), 60)"


def vx(*words, seconds=120, check=True):
    """A command of `vx`. Returns its exit code and the JSON it printed, or {}."""
    done = subprocess.run([os.environ.get("VX", "vx"), *words], capture_output=True, text=True,
                          timeout=seconds, check=False, stdin=subprocess.DEVNULL)
    if check and done.returncode:
        raise RuntimeError(f"vx {' '.join(words[:3])} ended with {done.returncode}: {(done.stderr or done.stdout)[-600:]}")
    try:
        return done.returncode, json.loads(done.stdout)
    except ValueError:
        return done.returncode, {}


def status(change):
    return vx("change", "status", change, "--json", check=False)[1]


def until(what, seconds, looked):
    """Waits until `looked` gives something, and returns it."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := looked():
            return found
        time.sleep(0.2)
    raise RuntimeError(f"{what}: not within {seconds} s")


class Machines:
    """Machines of one network. `peers` says which one each passes a new version on to."""

    def __init__(self, image, name, peers):
        disk = vx("disk", "from-image", image, "--architecture", "x86-64", "--name", f"{name}-base", "--json")[1]["id"]
        vx("disk", "wait", disk, seconds=300)
        net = vx("network", "create", "--name", name, "--json")[1]["id"]
        self.ids = {}
        for letter, peer in peers.items():
            own = vx("disk", "copy", disk, "--name", f"{name}-{letter}", "--json")[1]["id"]
            vx("disk", "wait", own)
            self.ids[letter] = vx(
                "machine", "create", own, "--name", f"{name}-{letter}", "--cpus", "1", "--memory", "256M",
                "--net", f"eth0={net}", "--known-as", f"eth0={letter}", *(("--env", f"PEER={peer}") if peer else ()),
                "--wait", "--json", "--", "python3", "-u", "-c", PROGRAM)[1]["id"]
        for letter in peers:
            until(f"{letter} answers", 60, lambda one=letter: self.life(one))
        self.letters = {machine: letter for letter, machine in self.ids.items()}

    def life(self, letter, path="/"):
        """What the program in a machine says, or {} when it cannot be asked."""
        return vx("machine", "exec", self.ids[letter], "--", "python3", "-c", ASK, path, check=False, seconds=30)[1]

    def lives(self):
        return {letter: self.life(letter) for letter in self.ids}

    def members(self, seen):
        return sorted(self.letters.get(one["machine"], "?") for one in seen.get("members", []))


def change_copy(change, machine, version, out):
    """Gives the copy of `machine` a version, which it passes on. Ends when all of them have it."""
    out["exit"], out["said"] = vx("change", "exec", change, machine, "--", "python3", "-c", ASK, "/to",
                                  str(version), check=False)


def begin(machine, key, limit):
    """Begins a change that other machines may join, and returns its id."""
    return vx("change", "begin", machine, "--ripple", "--key", key, "--limit", str(limit),
              "--most", str(MOST), "--json")[1]["id"]


class Watch(threading.Thread):
    """Looks again and again whether a machine runs, until it is told to stop."""

    def __init__(self, machine):
        super().__init__(daemon=True)
        self.machine, self.over, self.looks, self.other = machine, threading.Event(), 0, []

    def run(self):
        while not self.over.wait(0.1):
            _, seen = vx("machine", "get", self.machine, "--json", check=False)
            self.looks += 1
            if seen.get("phase", "").lower().removeprefix("phase_") != "running":
                self.other.append(seen.get("phase"))

    def end(self):
        self.over.set()
        self.join(30)
        return {"looks": self.looks, "not_running": self.other}


def joins(image, rounds):
    """a reaches b: b joins, and d is left alone."""
    machines = Machines(image, f"ripple-{os.getpid()}", {"b": None, "a": "b", "d": None})
    before, good = machines.lives(), 0
    for number in range(1, rounds + 1):
        version, row = number + 1, {"round": number}
        machines.life("d", "/fresh")
        watch = Watch(machines.ids["d"])
        watch.start()
        began = time.monotonic()
        change = begin(machines.ids["a"], f"joins-{os.getpid()}-{number}", 100)
        change_copy(change, machines.ids["a"], version, out := {})
        seen = until("the change is open or over", 60,
                     lambda one=change: (now := status(one)).get("state") not in (None, "holding") and now)
        row |= {"members": machines.members(seen),
                "asked_by_a": [one.get("askedBy") in asker for one, asker in zip(
                    seen["members"], ([None], [machines.ids["a"], seen["members"][0].get("copy")]))] == [True, True]}
        row["commit"] = vx("change", "commit", change, "--json", check=False)[0]
        row |= {"seconds": round(time.monotonic() - began, 1), "state": status(change).get("state"),
                "why": status(change).get("why"), "d_seen": watch.end()}
        after = machines.lives()
        row |= {"versions": {one: life.get("v") for one, life in after.items()}, "d_gap": after["d"].get("gap"),
                "lives_kept": all(life.get("life") == before[one]["life"] for one, life in after.items())}
        row["good"] = (out.get("exit") == 0 and row["members"] == ["a", "b"]
                       and row["asked_by_a"] and row["commit"] == 0
                       and row["state"] == "done" and row["versions"] == {"a": version, "b": version, "d": 1}
                       and row["lives_kept"] and row["d_gap"] is not None and row["d_gap"] < STILL
                       and row["d_seen"]["looks"] > 0 and not row["d_seen"]["not_running"])
        good += row["good"]
        print(json.dumps(row), flush=True)
        if not row["good"]:
            print(json.dumps({"copy": out, "change": status(change)}), flush=True)
            break                  # the next round would start from something else
    print(json.dumps({"test": "joins", "good": good, "of": rounds}), flush=True)
    return good == rounds


def undone(machines, before, change):
    """Waits until a change that was given up has ended. Returns what must be true of it then."""
    seen = until("the change has ended", 90, lambda: (now := status(change)).get("ended") and now)
    lives = until("all machines answer again", 90,
                  lambda: all((found := machines.lives()).values()) and found)
    return seen, {"state": seen["state"], "why": seen.get("why"), "members": machines.members(seen),
                  "commit": vx("change", "commit", change, "--json", check=False)[0],
                  "versions": {one: life["v"] for one, life in lives.items()},
                  "all_old": all(life["v"] == 1 for life in lives.values()),
                  "lives_kept": all(life["life"] == before[one]["life"] for one, life in lives.items())}


def chain(image, _):
    """Ten in a row, and eight at most."""
    names = [f"m{number}" for number in range(10)]
    machines = Machines(image, f"chain-{os.getpid()}", dict(zip(names, [*names[1:], None])))
    before, began = machines.lives(), time.monotonic()
    change = begin(machines.ids["m0"], f"chain-{os.getpid()}", 300)
    change_copy(change, machines.ids["m0"], 2, out := {})
    _, row = undone(machines, before, change)
    row |= {"test": "chain", "seconds": round(time.monotonic() - began, 1), "copy": out}
    row["good"] = (row["state"] == "aborted" and row["members"] == names[:MOST] and "may have 8 machines" in row["why"]
                   and row["commit"] == 1 and row["all_old"] and row["lives_kept"] and out["exit"] != 0)
    print(json.dumps(row), flush=True)
    return row["good"]


def asleep(image, _):
    """a reaches b, which sleeps: no worker has b, and the change must not end without it."""
    machines = Machines(image, f"asleep-{os.getpid()}", {"b": None, "a": None, "d": None})
    before, (a, b) = machines.lives(), (machines.ids["a"], machines.ids["b"])
    address = vx("machine", "exec", b, "--", "python3", "-c", WHERE)[1]["at"]
    vx("machine", "hibernate", b)
    until("b sleeps", 90, lambda: "hibernated" in vx("machine", "get", b, "--json")[1].get("phase", "").lower())
    began = time.monotonic()
    change = begin(a, f"asleep-{os.getpid()}", 100)
    reached = vx("change", "exec", change, a, "--", "python3", "-c", CALL, address, check=False)[0]
    first = vx("change", "commit", change, "--json", check=False)[0]
    seconds = round(time.monotonic() - began, 1)
    vx("machine", "wake", b)
    _, row = undone(machines, before, change)
    row |= {"test": "asleep", "b": b, "address": address, "seconds": seconds, "copy": reached, "first_commit": first}
    row["good"] = (row["state"] == "aborted" and row["members"] == ["a"] and address in row["why"] and b in row["why"]
                   and reached != 0 and first == row["commit"] == 1 and row["all_old"] and row["lives_kept"])
    print(json.dumps(row), flush=True)
    return row["good"]


def ignored(image, _):
    """Nobody acts on what the copy reached, and its caller asks for the commit all the same."""
    machines = Machines(image, f"ignored-{os.getpid()}", {"b": None, "a": "b", "d": None})
    before, limit = machines.lives(), 20
    change = begin(machines.ids["a"], f"ignored-{os.getpid()}", limit)
    asks = threading.Thread(target=change_copy, args=(change, machines.ids["a"], 2, out := {}), daemon=True)
    asks.start()
    time.sleep(5)                  # the copy has tried to reach b by now
    commits = []
    while status(change).get("state") != "aborted" and len(commits) < 10:
        commits.append(vx("change", "commit", change, "--json", check=False)[0])
    _, row = undone(machines, before, change)
    asks.join(130)
    row |= {"test": "ignored", "commits": commits, "copy": out}
    row["good"] = (row["state"] == "aborted" and row["members"] == ["a"] and "time limit" in row["why"] and commits
                   and 0 not in commits and row["commit"] == 1 and row["all_old"] and row["lives_kept"])
    print(json.dumps(row), flush=True)
    return bool(row["good"])


def main(words):
    tests = {"joins": joins, "chain": chain, "asleep": asleep, "ignored": ignored}
    if len(words) not in (2, 3) or words[0] not in tests:
        print(__doc__[__doc__.index("usage:"):].split("\n", 1)[0], file=sys.stderr)
        return 2
    return 0 if tests[words[0]](words[1], int(words[2]) if len(words) == 3 else 30) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
