"""Is "done" true on every server? For `vx change` on the two servers of servers.sh.

Machines a and b change together. c asks them from inside their network, and callers outside ask
them through the public ports. Each question opens a connection of its own, so the routes that the
kernel holds at that moment decide who answers. c rests while a change is open: an answer to a
connection of c would be a contact with c, and so the change would be given up without it.

usage: enforced.py frozen|changes FOLDER IMAGE [ROUNDS]
       enforced.py judge FOLDER
       enforced.py call ADDRESS PATH [HOLD] (for itself: one caller, that rests while HOLD exists)
  frozen   the worker program of a server that has no part in the change stands still: the commit
           must name that server and not say done. When the program goes on, the change is done
  changes  ROUNDS changes in a row (200): no question that is asked after the command said done may
           get an old answer
  judge    reads the records of a run again, and says what they show
Writes FOLDER/WAY.jsonl, the answers of each caller, and FOLDER/done.jsonl, when the command had
said done and the version, both in seconds of one clock. Prints one line of JSON for each change.
Exit code 0 when all came out as it must.
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT, PATIENCE, PAUSE = 8000, 5, 0.02     # seconds to wait for an answer, and between two questions
LOST = (OSError, ValueError)
# In each machine: a version and the number of its life, in memory alone. c asks for others.
PROGRAM = """
import http.server, json, os, urllib.request
state = {"v": 1, "life": os.urandom(8).hex()}
class Door(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        peer = self.path.strip("/")
        try: self.say(200, json.load(urllib.request.urlopen("http://" + peer + ":8000/", timeout=5)) if peer else state)
        except OSError as error: self.say(503, str(error))
    def do_POST(self):
        state["v"] = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); self.say(200, state)
    def say(self, code, what):
        what = json.dumps(what).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(what))); self.end_headers()
        self.wfile.write(what)
    def log_message(self, *_): pass
http.server.ThreadingHTTPServer(("", 8000), Door).serve_forever()
"""
TO = "import sys, urllib.request as r; r.urlopen('http://127.0.0.1:8000/', sys.argv[1].encode(), timeout=10).read()"


class Broken(RuntimeError):
    """The test itself did not work. It says nothing about the change."""


def call(address, path, hold=None):
    """One caller, until it is stopped. Prints a line for each answer: when it was asked, the
    version, the life. Its name with `.rests` is there while it has no question on the way."""
    hold = hold and Path(hold)
    rests = hold and hold.with_name(f"{path}.rests")
    while True:
        if hold and hold.exists():
            rests.touch()
            while hold.exists():
                time.sleep(0.002)
            rests.unlink()
        asked = time.monotonic()
        try:
            with urllib.request.urlopen(f"http://{address}/{path}", timeout=2 * PATIENCE) as answer:
                said = json.load(answer)
            print(json.dumps([asked, said["v"], said["life"]]), flush=True)
        except LOST:
            pass                          # a machine that is held does not answer
        time.sleep(PAUSE)


def vx(*words, seconds=120, codes=(0,)):
    """A command of `vx`. Returns its exit code and the JSON it printed, or {}."""
    done = subprocess.run(["vx", *words], capture_output=True, text=True, timeout=seconds, check=False,
                          stdin=subprocess.DEVNULL)
    if done.returncode not in codes:
        raise Broken(f"vx {' '.join(words[:3])} ended with {done.returncode}: {(done.stderr or done.stdout)[-600:]}")
    try:
        return done.returncode, json.loads(done.stdout)
    except ValueError:
        return done.returncode, {}


class Notes:
    """The answers of one caller so far, from its file."""

    def __init__(self, path):
        self.file, self.rest, self.rows = path.open(encoding="utf-8"), "", []

    def read(self):
        *lines, self.rest = (self.rest + self.file.read()).split("\n")
        self.rows += [json.loads(line) for line in lines]
        return self.rows


def old_after(rows, dones):
    """The answers that are older than a change that was done before they were asked for.
    `dones` has a pair for each change: when the command had said done, and the version."""
    old, newest, after = [], 1, sorted(dones)
    for asked, version, life in sorted(rows):
        while after and after[0][0] < asked:
            newest = after.pop(0)[1]
        if version < newest:
            old.append([asked, version, life])
    return old


def judge(rows, dones):
    """What the callers noted: how many answers, and every old one. `rows` has those of each way."""
    lives = {letter: {row[2] for way in (letter, f"c-{letter}") for row in rows[way]} for letter in "ab"}
    return {"answers": sum(map(len, rows.values())), "old": {way: old_after(kept, dones) for way, kept in rows.items()},
            "lives_kept": all(len(each) == 1 for each in lives.values())}


def records(folder):
    """The records of a run, as `judge` wants them."""
    rows = {way: Notes(folder / f"{way}.jsonl").read() for way in ("a", "b", "c-a", "c-b")}
    return rows, Notes(folder / "done.jsonl").read()


class Site:
    """Three machines of one network, and the callers."""

    def __init__(self, folder, image):
        name = f"enforced-{int(time.time())}"
        base = vx("disk", "from-image", image, "--architecture", "x86-64", "--name", name, "--json")[1]["id"]
        vx("disk", "wait", base, seconds=300)
        net = vx("network", "create", "--name", name, "--json")[1]["id"]
        self.ids, self.notes, self.callers, self.dones, doors = {}, {}, [], [], {}
        self.hold, self.said_done = folder / "hold", folder / "done.jsonl"
        for letter, server in {"a": 0, "b": 0, "c": 1}.items():
            disk = vx("disk", "copy", base, "--name", f"{name}-{letter}", "--json")[1]["id"]
            vx("disk", "wait", disk)
            self.ids[letter] = vx(
                "machine", "create", disk, "--name", f"{name}-{letter}", "--on", f"worker-{server}", "--cpus", "1",
                "--memory", "256M", "--net", f"eth0={net}", "--known-as", f"eth0={letter}", "--wait", "--json",
                "--", "python3", "-u", "-c", PROGRAM)[1]["id"]
            port = vx("port", "allocate", "ports", "tcp", "--name", f"{name}-{letter}",
                      "--to", f"{self.ids[letter]}:eth0:{PORT}", "--json")[1]
            doors[letter] = f"{port['address'].partition('/')[0]}:{port['port']}"
        for way, door, path in (("a", "a", ""), ("b", "b", ""), ("c-a", "c", "a"), ("c-b", "c", "b")):
            log = folder / f"{way}.jsonl"
            with log.open("w") as out:
                self.callers.append(subprocess.Popen(
                    ["sudo", "ip", "netns", "exec", "ts-client", sys.executable, "-B", __file__, "call", doors[door], path,
                     *([str(self.hold)] if path else [])], stdout=out))
            self.notes[way] = Notes(log)
        self.answered(0, 90)

    def answered(self, since, seconds=60):
        """Waits until each caller has an answer to a question that it asked after `since`."""
        end = time.monotonic() + seconds
        while silent := [way for way, notes in self.notes.items() if not any(row[0] > since for row in notes.read()[-50:])]:
            if time.monotonic() > end:
                raise Broken(f"no answer to {silent} in {seconds} s. Asked inside the machines: {self.inside()}")
            time.sleep(0.05)

    def inside(self):
        """What each machine answers to itself: is it the machine that is silent, or the way to it?"""
        words = ("--", "python3", "-c", "import urllib.request as r; print(r.urlopen('http://127.0.0.1:8000/', timeout=5).read().decode())")
        return {letter: vx("machine", "exec", one, *words, codes=range(256)) for letter, one in self.ids.items()}

    def on(self, machine):
        """The server that a machine is on."""
        return vx("machine", "get", machine, "--json")[1].get("on")

    def rest(self, seconds=30):
        """Lets c finish its questions and ask no more, until `go_on`."""
        self.hold.touch()
        end = time.monotonic() + seconds
        while not all(self.hold.with_name(f"{letter}.rests").exists() for letter in "ab"):
            if time.monotonic() > end:
                raise Broken(f"c still asks after {seconds} s")
            time.sleep(0.01)

    def go_on(self):
        self.hold.unlink()

    def begin(self, version):
        """A change of a and b, with the new version in both copies."""
        self.rest()
        change = vx("change", "begin", self.ids["a"], self.ids["b"], "--limit", "120", "--json")[1]
        for letter in "ab":
            code, _ = vx("change", "exec", change["id"], self.ids[letter], "--", "python3", "-c", TO, str(version), codes=range(256))
            if code:
                seen = vx("change", "status", change["id"], "--json", codes=(0, 1, 2))[1]
                raise Broken(f"no new version in the copy of {letter}: {code}, {seen}")
        return change

    def commit(self, change, version):
        """What the command ends with, and its answer. 0 is the promise that this test checks."""
        code, said = vx("change", "commit", change["id"], "--json", codes=(0, 1, 2))
        if code == 0:
            self.dones.append((time.monotonic(), version))
            with self.said_done.open("a") as out:
                print(json.dumps(self.dones[-1]), file=out)
            self.go_on()
        return code, said

    def judged(self):
        """Waits for an answer to a question after the last change, and judges them all."""
        self.answered(self.dones[-1][0])
        return judge({way: notes.read() for way, notes in self.notes.items()}, self.dones)

    def end(self):
        """Stops the callers. They run below `sudo`, which hands the signal on."""
        for caller in self.callers:
            subprocess.run(["sudo", "kill", "-TERM", str(caller.pid)], check=False)


def worker(number, word):
    subprocess.run([str(HERE / "lose.sh"), "worker", str(number), word], check=True, timeout=240)


def frozen(site, _):
    """A server without a part in the change, whose worker program stands still."""
    change = site.begin(2)
    used = {site.on(one[key]) for one in change["members"] for key in ("machine", "copy")}
    free = [number for number in (0, 1) if f"worker-{number}" not in used]
    if not free:
        raise Broken(f"both servers have a part in the change: {change}")
    name = f"worker-{free[0]}"
    worker(free[0], "off")
    try:
        code, said = site.commit(change, 2)
        asked = vx("change", "status", change["id"], "--json", codes=(0, 1, 2))[0]
    finally:
        worker(free[0], "on")
    after, done = site.commit(change, 2)
    row = {"test": "frozen", "frozen": name, "code": code, "state": said.get("state"), "waiting_for": said.get("waitingFor"),
           "status": asked, "code_after": after, "state_after": done.get("state")}
    row["good"] = code == asked == 2 and row["state"] != "done" and name in (row["waiting_for"] or []) and after == 0
    if row["good"]:
        row |= site.judged()
        row["good"] = row["lives_kept"] and not any(row["old"].values())
    print(json.dumps(row), flush=True)
    return row["good"]


def changes(site, rounds):
    """One change after the other, with callers that never stop asking."""
    across = {"c-a": 0, "c-b": 0}         # after how many changes the two were on different servers
    for version in range(2, rounds + 2):
        began = time.monotonic()
        code, said = site.commit(site.begin(version), version)
        if code:
            print(json.dumps({"change": version - 1, "code": code, "said": said}), flush=True)
            return False
        site.answered(site.dones[-1][0])
        servers = [site.on(site.ids[letter]) for letter in "abc"]
        across["c-a"] += servers[2] != servers[0]
        across["c-b"] += servers[2] != servers[1]
        print(json.dumps({"change": version - 1, "seconds": round(time.monotonic() - began, 1), "on": servers}), flush=True)
    row = {"test": "changes", "done": len(site.dones), "across_servers": across} | site.judged()
    row["good"] = len(site.dones) == rounds and row["lives_kept"] and not any(row["old"].values())
    print(json.dumps(row), flush=True)
    return row["good"]


def main(words):
    tests = {"frozen": frozen, "changes": changes}
    if words[:1] == ["call"]:
        call(*words[1:])
    if words[:1] == ["judge"] and len(words) == 2:
        rows, dones = records(Path(words[1]))
        row = {"test": "judge", "done": len(dones)} | judge(rows, dones)
        print(json.dumps(row))
        return 0 if row["lives_kept"] and not any(row["old"].values()) else 1
    if len(words) not in (3, 4) or words[0] not in tests:
        print(__doc__[__doc__.index("usage:"):].split("\n", 1)[0], file=sys.stderr)
        return 2
    folder = Path(words[1])
    folder.mkdir(parents=True, exist_ok=True)
    site = Site(folder, words[2])
    try:
        return 0 if tests[words[0]](site, int(words[3]) if len(words) == 4 else 200) else 1
    finally:
        site.end()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
