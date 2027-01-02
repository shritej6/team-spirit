"""Moves a machine to the other server before each step of an upgrade that runs in it.

Runs on the host. Two machines share a network: one with nginx and the upgrade
(server.py), one with its customers (customers.py). The upgrade is held before a step.
Virtax moves the whole machine, running, to the other server. There the step is done,
and the upgrade is held again. So a whole upgrade takes as many moves as it has steps.

usage: move.py FOLDER NAME DISK HOW move|stay [STEPS]
HOW: now, cut or slip (server.py). `stay`: the same waits, and no move, to compare.
STEPS: after so many the rest goes on without a stop. Writes FOLDER/NAME.jsonl: one line
for each step, and the end. summary.py judges it. This program judges nothing.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

NOTES, WORKERS = "/run/move", ("worker-0", "worker-1")
SOON, TRIES, STAY = 150, 5, 2.0


class Broken(Exception):
    """No verdict: the test itself did not work."""


def vx(*words, patience=180, codes=(0,)):
    """Runs Virtax's command line program. Returns its exit code and what it prints."""
    done = subprocess.run(["vx", *words], capture_output=True, text=True, timeout=patience, check=False)
    if done.returncode not in codes:
        raise Broken(f"vx {' '.join(words[:2])} ended with {done.returncode}: {(done.stderr or done.stdout).strip()[-500:]}")
    return done.returncode, done.stdout


def inside(machine, script, *words):
    """Runs a shell script in the machine. Just after a move Virtax can say for a moment
    that there is no such machine, so it is asked again for some seconds."""
    until = time.monotonic() + 20
    while True:
        try:
            return vx("machine", "exec", machine, "--no-terminal", "--", "sh", "-c", script, "x", *words)[1]
        except Broken:
            if time.monotonic() > until:
                raise
            time.sleep(0.2)


def note(machine, name, *others):
    """Waits in the machine for one of these notes. Returns its name and what it says."""
    script = f"""cd {NOTES}; n=0; while [ $n -lt 1000 ]; do
      for f in broken "$@"; do [ ! -e "$f" ] || {{ echo "$f"; cat "$f"; exit; }}; done; sleep 0.02; n=$((n+1)); done"""
    until = time.monotonic() + SOON
    while time.monotonic() < until:
        found, _, said = inside(machine, script, name, *others).partition("\n")
        if found == "broken":
            raise Broken(json.loads(said))
        if found:
            return found, json.loads(said)
    raise Broken(f"no note {name} came")


def window(customers, name, every=False):
    """What the customers saw since the last call. `every`: each old one must answer now."""
    inside(customers, f'echo "$1" >{NOTES}/put && mv {NOTES}/put {NOTES}/mark', name + (" all" if every else ""))
    return note(customers, f"window-{name}")[1]


def record(machine):
    """What Virtax says of a machine."""
    return json.loads(vx("machine", "get", machine, "--json")[1])


def start(name, disk, network, worker, program):
    """A machine from a copy of the disk. Returns its id and its address."""
    copy = json.loads(vx("disk", "copy", disk, "--name", name, "--json")[1])["id"]
    vx("disk", "wait", copy)
    made = vx("machine", "create", copy, "--name", name, "--on", worker, "--cpus", "1", "--memory", "512M",
              "--net", f"eth0={network}", "--wait", "--json", "--",
              "sh", "-c", f"mkdir -p {NOTES}; exec python3 -B /opt/move/{program} 2>/log")[1]
    machine = json.loads(made)["id"]
    nets = [one for one in record(machine)["shape"]["devices"] if one.get("kind") == "net"]
    return machine, nets[0]["address"].partition("/")[0]


def move(machine):
    """Moves it to the other server. A move that Virtax called off is tried again, and noted."""
    source = record(machine)["on"]
    target, off = WORKERS[1 - WORKERS.index(source)], []
    begun = time.monotonic()
    while True:
        code, _ = vx("machine", "move", machine, "--to", target, "--wait", "--json", codes=(0, 4))
        if code == 0:
            break
        off.append((record(machine).get("calledOff") or {}).get("why", "no reason given"))
        if len(off) == TRIES:
            raise Broken(f"called off {TRIES} times: {off}")
        time.sleep(1)
    return {"from": source, "to": record(machine)["on"], "seconds": round(time.monotonic() - begun, 2), "called_off": off}


def one_step(server, customers, way, name, stop):
    """One stop of the upgrade. Returns what to write down."""
    number = stop["number"]
    before = window(customers, f"{name}-before")
    moved = move(server) if way == "move" else time.sleep(STAY)
    # While nginx is held it answers nobody, moved or not. Then the next look tells.
    during = window(customers, f"{name}-during", every=not stop["nginx_held"])
    inside(server, f"touch {NOTES}/on-{number}")
    seen = note(server, f"seen-{number}")[1]
    return {**stop, "moved": moved, "before": before, "during": during, "seen": seen}


def explain(machines):
    """Prints what can be known of the machines of a test that did not work."""
    for machine in machines:
        for look in (lambda: {key: record(machine).get(key) for key in ("phase", "on", "moving", "calledOff")},
                     lambda: vx("machine", "exec", machine, "--no-terminal", "--", "tail", "-n", "20", "/log")[1]):
            try:
                print(machine, look(), file=sys.stderr)
            except Broken as error:
                print(machine, error, file=sys.stderr)


def run(out, name, disk, how, way, limit):
    """One upgrade, from its first step to its last."""
    network = json.loads(vx("network", "create", "--name", name, "--json")[1])["id"]
    server, address = start(f"{name}-server", disk, network, WORKERS[0], f"server.py {how}")
    note(server, "ready")
    customers, _ = start(f"{name}-customers", disk, network, WORKERS[1], f"customers.py {address}")
    note(customers, "ready")
    with open(out / f"{name}.jsonl", "w", encoding="utf-8") as file:
        def write(row):
            file.write(json.dumps(row) + "\n")
            file.flush()
        write({"what": "begin", "how": how, "way": way, "server": server, "customers": window(customers, "begin", every=True)})
        inside(server, f"touch {NOTES}/begin")
        for number in range(1, limit + 1):
            found, stop = note(server, f"held-{number}", "result")
            if found == "result":
                break
            row = one_step(server, customers, way, str(number), stop)
            write({"what": "step", **row})
            print(time.strftime("%T"), number, stop["step"], row["moved"], row["during"]["longest_s"], row["seen"]["changed"], row["during"]["lost"], flush=True)
        else:
            inside(server, f'for n in $(seq 400); do touch "{NOTES}/on-$n"; done')
        result = note(server, "result")[1]
        write({"what": "end", **result, "customers": window(customers, "end", every=True), "later": window(customers, "later", every=True)})
    for machine in (server, customers):
        vx("machine", "stop", machine, "--force", "--wait")
        vx("machine", "remove", machine, "--disks", "all")
    vx("network", "remove", network)


if __name__ == "__main__":
    folder, NAME, DISK, HOW, WAY, *MOST = sys.argv[1:]
    try:
        run(Path(folder), NAME, DISK, HOW, WAY, int(MOST[0]) if MOST else 400)
    except Broken:
        explain([one["id"] for one in json.loads(vx("machine", "list", "--json")[1])["machines"]
                 if (one.get("name") or "").startswith(f"{NAME}-")])
        raise
