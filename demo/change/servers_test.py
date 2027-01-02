"""Proves that servers.sh and lose.sh do what they say: a server is lost, and it comes back.

Runs on the runner, outside both servers. Each server has one machine with a counter. Each
counter has one caller, who asks for the next number without a pause, through Virtax's
entrance, and keeps the connection as long as it lives. Then a server is taken away six
times. The callers' notes say if it was away, and if its counter still knows its numbers.

usage: servers_test.py run FOLDER IMAGE
       servers_test.py call ADDRESS PORT (for itself: one caller)
run: writes FOLDER/servers.json, and ends with 1 when a loss was not as it should be, or
when the judge does not find a planted fault.
"""
import json
import socket
import subprocess
import sys
import time
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADDRESS, PORTS = "192.168.78.1", (7000, 7001)
LOSSES = (("power", 1), ("cut", 1), ("freeze", 1), ("power", 0), ("power", 1))
LATER = "worker, then power"  # a sixth loss, as a test does it in the middle of a change
# In the machine: each answer is the life of this process and the next number. The number
# is on the disk before the answer leaves, unless the word is `forget`, a planted fault.
COUNTER = """
import os, socket, sys, threading, uuid
life, lock = uuid.uuid4().hex[:8], threading.Lock()
if not os.path.exists("/count"):
    with open("/new", "w") as new:
        new.write("%020d" % 0); new.flush(); os.fsync(new.fileno())
    os.rename("/new", "/count"); os.sync()
store = os.open("/count", os.O_RDWR)
def serve(caller):
    with caller:
        for _ in caller.makefile("rb"):
            with lock:
                number = int(os.pread(store, 20, 0)) + 1
                os.pwrite(store, b"%020d" % number, 0)
                if sys.argv[1] == "keep": os.fsync(store)
            caller.sendall(b"%s %d\\n" % (life.encode(), number))
door = socket.create_server(("", 7000))
while True: threading.Thread(target=serve, args=(door.accept()[0],), daemon=True).start()
"""


def call(address, port):
    """One caller. Prints a line for each answer: when, on which connection, life, number.
    It waits 30 s for an answer, so that a slow move does not look like a lost connection."""
    connection = 0
    while True:
        try:
            with socket.create_connection((address, port), timeout=3) as line:
                connection += 1
                line.settimeout(30)
                answers = line.makefile("r")
                while True:
                    line.sendall(b"next\n")
                    life, number = answers.readline().split()
                    print(json.dumps([time.monotonic(), connection, life, int(number)]), flush=True)
                    time.sleep(0.02)
        except (OSError, ValueError):
            time.sleep(0.1)


def vx(*words):
    """Runs Virtax's command line program and returns what it prints, read as JSON."""
    done = subprocess.run(["vx", *words[:2], "--json", *words[2:]], stdout=subprocess.PIPE, text=True, timeout=300, check=True)
    return json.loads(done.stdout) if done.stdout.strip().startswith("{") else None


def answers(log):
    """The notes of a caller so far. The last line can be half written."""
    return [json.loads(line) for line in log.read_text().splitlines(keepends=True) if line.endswith("\n")]


def until_answer(log, since, seconds=120):
    """Waits for an answer after this time. Returns when it came, or None."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = [one[0] for one in answers(log)[-200:] if one[0] > since]
        if found:
            return found[0]
        time.sleep(0.2)
    return None


def machine(number, image, word, folder):
    """A machine with the counter on one server, its public port and its caller."""
    name = f"count-{number}-{word}"
    disk = vx("disk", "from-image", image, "--architecture", "x86-64", "--name", name)["id"]
    subprocess.run(["vx", "disk", "wait", disk], stdout=subprocess.DEVNULL, check=True)
    network = vx("network", "create", "--name", name)["id"]
    made = vx("machine", "create", disk, "--name", name, "--on", f"worker-{number}", "--cpus", "1", "--memory", "256M",
              "--net", f"eth0={network}", "--wait", "--", "python3", "-c", COUNTER, word)["id"]
    port = PORTS[number] + (10 if word == "forget" else 0)
    vx("port", "allocate", "ports", "tcp", "--name", name, "--port", str(port), "--to", f"{made}:eth0:7000")
    log = folder / f"{name}.jsonl"
    with log.open("w") as out:
        caller = subprocess.Popen(["sudo", "ip", "netns", "exec", "ts-client", sys.executable, "-B", __file__,
                                   "call", ADDRESS, str(port)], stdout=out)
    if not until_answer(log, 0):
        raise SystemExit(f"{name} does not answer")
    return made, log, caller


def judge(lost, other, begun, back, dead):
    """What is wrong with a loss, from the notes of both callers. Empty when all is right."""
    wrong = []
    if dead is None:
        wrong.append("Virtax never called the server dead")
    # A moment for what was on its way when the server went.
    if any(begun + 0.5 < one[0] < back for one in lost):
        wrong.append("the lost server still answered")
    if not [one for one in lost if one[0] >= back]:
        wrong.append("its counter did not come back")
    if any(after[3] <= before[3] for before, after in pairwise(lost)):
        wrong.append("a number that was answered is lost")
    during = [one for one in other if begun < one[0] < back]
    if not during or {one[1:3] == other[0][1:3] for one in during} != {True}:
        wrong.append("the other server did not go on")
    return wrong


def longest(notes, begun, end):
    """The longest time without an answer between two moments."""
    times = [begun, *[one[0] for one in notes if begun < one[0] < end], end]
    return round(max(after - before for before, after in pairwise(times)), 2)


def lose(kind, number, logs):
    """Takes a server away, waits until its counter is back, and judges."""
    row = {}
    if kind == LATER:
        subprocess.run([HERE / "lose.sh", "worker", str(number), "off"], check=True)
        stopped = time.monotonic()
        row["machine_runs_on_without_worker"] = until_answer(logs[number], stopped + 3, 10) is not None
    begun, word = time.monotonic(), "power" if kind == LATER else kind
    done = subprocess.run([HERE / "lose.sh", word, str(number)], stdout=subprocess.PIPE, text=True, timeout=400, check=True)
    row |= json.loads(done.stdout) | {"kind": kind}
    back = begun + row["back"]
    answered = until_answer(logs[number], back)
    notes = {one: [line for line in answers(logs[one]) if line[0] > begun - 5] for one in (0, 1)}
    row["answers_again"] = answered and round(answered - begun, 2)
    row["same_process"] = len({one[2] for one in notes[number]}) == 1
    row["longest_wait_on_other"] = longest(notes[1 - number], begun, back)
    row["wrong"] = judge(notes[number], notes[1 - number], begun, back, row["dead"])
    print(json.dumps(row), flush=True)
    return row


def moved(made, log):
    """Moves a running machine there and back. Is its caller still on the same connection?"""
    begun, first = time.monotonic(), answers(log)[-1]
    for target in ("worker-1", "worker-0"):
        vx("machine", "move", made, "--to", target, "--wait")
    time.sleep(2)
    last = answers(log)[-1]
    row = {"moves": 2, "same_connection": first[1:3] == last[1:3] and last[0] > time.monotonic() - 1,
           "longest_wait": longest(answers(log), begun, time.monotonic())}
    print(json.dumps(row), flush=True)
    return row


def planted(logs, forgets):
    """Faults that must be found. Returns those that were not."""
    missed, begun = [], time.monotonic()
    time.sleep(3)
    notes = [[one for one in answers(log) if one[0] > begun - 1] for log in logs]
    if "the lost server still answered" not in judge(notes[1], notes[0], begun, time.monotonic(), None):
        missed.append("a loss that did not happen")
    subprocess.run([HERE / "lose.sh", "power", "1", "off"], check=True)
    if subprocess.run([HERE / "servers.sh", "healthy", "1", "15"], check=False).returncode == 0:
        missed.append("a server that stays away")
    subprocess.run([HERE / "lose.sh", "power", "1", "on"], check=True)
    until_answer(forgets, time.monotonic())
    if "a number that was answered is lost" not in judge(answers(forgets), notes[0], begun, time.monotonic(), 1):
        missed.append("a counter that does not sync")
    return missed


def run(folder, image):
    """The whole test. Returns its exit code."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    made = [machine(number, image, "keep", folder) for number in (0, 1)]
    forget = machine(1, image, "forget", folder)
    logs = [one[1] for one in made]
    result = {"move": moved(made[0][0], logs[0]), "losses": [lose(kind, number, logs) for kind, number in (*LOSSES, (LATER, 1))]}
    result["faults_not_found"] = planted(logs, forget[1])
    for _, _, caller in [*made, forget]:
        subprocess.run(["sudo", "kill", str(caller.pid)], check=False)
    (folder / "servers.json").write_text(json.dumps(result, indent=1) + "\n")
    good = sum(not one["wrong"] for one in result["losses"])
    print(f"{good} of {len(result['losses'])} losses as they should be; planted faults not found: {result['faults_not_found'] or 'none'}")
    return int(good < len(result["losses"]) or bool(result["faults_not_found"]))


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"] and len(sys.argv) == 4:
        sys.exit(run(*sys.argv[2:]))
    if sys.argv[1:2] == ["call"] and len(sys.argv) == 4:
        call(sys.argv[2], int(sys.argv[3]))
    sys.exit(__doc__[__doc__.index("usage:"):])
