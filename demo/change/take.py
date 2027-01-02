"""Records real `vx change` commands on real machines, for the film and not as a counted test.
web passes each update on to orders. Only web is named in the change, and orders joins it.

usage: take.py IMAGE FOLDER [TAKES]
Writes FOLDER/take-N.jsonl (3 takes): every command as it was typed, each line it printed with
the seconds since the take began, and its exit code. Nothing is left out or changed.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from ripple import until, vx

# Serves the version of one machine, and passes an update on to PEER before it takes it.
SERVER = """
import http.server, os, urllib.request
name, peer, now = os.environ["NAME"], os.environ.get("PEER"), ["1"]
class Door(http.server.BaseHTTPRequestHandler):
    def do_GET(self): self.say("")
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        said = urllib.request.urlopen("http://" + peer + ":8000", body, 60).read().decode() if peer else ""
        now[0] = body.decode(); self.say(said)
    def say(self, before):
        said = (before + name + " runs version " + now[0] + "\\n").encode()
        self.send_response(200); self.send_header("Content-Length", str(len(said))); self.end_headers()
        self.wfile.write(said)
    def log_message(self, *_): pass
http.server.ThreadingHTTPServer(("", 8000), Door).serve_forever()
"""
# The two commands in each machine: `version`, and `update N`.
ASK = """#!/usr/local/bin/python3
import sys, urllib.request
body = sys.argv[1].encode() if len(sys.argv) > 1 else None
print(urllib.request.urlopen("http://127.0.0.1:8000", body, 60).read().decode(), end="")
"""
WRITE = "import os, sys; p = '/usr/local/bin/' + sys.argv[1]; open(p, 'w').write(sys.argv[2]); os.chmod(p, 0o755)"


def machines(image):
    disk = vx("disk", "from-image", image, "--architecture", "x86-64", "--name", "base", "--json")[1]["id"]
    vx("disk", "wait", disk, seconds=300)
    net = vx("network", "create", "--name", "shop", "--json")[1]["id"]
    ids = {}
    for name, peer in (("orders", None), ("web", "orders"), ("mail", None)):
        own = vx("disk", "copy", disk, "--name", name, "--json")[1]["id"]
        vx("disk", "wait", own)
        ids[name] = vx(
            "machine", "create", own, "--name", name, "--cpus", "1", "--memory", "256M", "--net", f"eth0={net}",
            "--known-as", f"eth0={name}", "--env", f"NAME={name}", *(("--env", f"PEER={peer}") if peer else ()),
            "--wait", "--json", "--", "python3", "-u", "-c", SERVER)[1]["id"]
        for command in ("version", "update"):
            vx("machine", "exec", ids[name], "--", "python3", "-c", WRITE, command, ASK)
        until(f"{name} answers", 60, lambda one=ids[name]: vx("machine", "exec", one, "--", "version", check=False)[0] == 0)
    return ids


class Take:
    def __init__(self, path):
        self.file, self.began = path.open("w", encoding="utf-8"), time.monotonic()

    def note(self, **what):
        line = json.dumps({"t": round(time.monotonic() - self.began, 3), **what})
        print(line, file=self.file, flush=True)
        print(line, flush=True)

    def run(self, *command):
        """Runs a command as it is typed, and returns its exit code and lines."""
        self.note(command=command)
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                              text=True) as running:
            lines = []
            for line in running.stdout:
                lines.append(line.rstrip("\n"))
                self.note(line=lines[-1])
        self.note(exit=running.returncode)
        return running.returncode, lines


def record(path, ids, version):
    take = Take(path)

    def versions(web, orders):
        said = [take.run("vx", "machine", "exec", ids[name], "--", "version")[1] for name in ("web", "orders", "mail")]
        return said == [[f"web runs version {web}"], [f"orders runs version {orders}"], ["mail runs version 1"]]

    good = versions(version - 1, version - 1)
    code, lines = take.run("vx", "change", "begin", "web", "--ripple")
    change = re.search(r"chg_\w+", "\n".join(lines)).group()
    good &= code == 0 and not any("orders" in line for line in lines)
    good &= take.run("vx", "change", "exec", change, "web", "--", "update", str(version))[0] == 0
    good &= any("orders" in line for line in take.run("vx", "change", "status", change)[1])
    good &= take.run("vx", "change", "commit", change)[0] == 0
    good &= take.run("vx", "change", "status", change)[0] == 0
    return versions(version, version) and good


def main(words):
    if len(words) not in (2, 3):
        print(__doc__[__doc__.index("usage:"):].split("\n", 1)[0], file=sys.stderr)
        return 2
    folder = Path(words[1])
    folder.mkdir(parents=True, exist_ok=True)
    ids = machines(words[0])
    good = [record(folder / f"take-{number}.jsonl", ids, number + 1)
            for number in range(1, int(words[2]) + 1 if len(words) == 3 else 4)]
    print(f"good takes: {good}", file=sys.stderr)
    return 0 if all(good) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
