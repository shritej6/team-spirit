"""One future of the killed upgrade, run again on plain Linux without Virtax.

A future is one world of that run: the upgrade of nginx is killed at one step. The
checker starts this program for each future (README.md, "Software that can be
repeated"). It makes a fresh nginx as demo/upgrade/setup.sh does. It asks the checker
at which step to kill, lets demo/upgrade/mission.py do that, and gives the verdict.
An upgrade that takes other steps than the recorded ones gets no verdict, because
then it is not the same future.

usage: python3 -m checker --models MODELS RECORDS -- python3 -B checker/upgrade.py now|before STEPS [LOG]
STEPS is the run's list of steps. LOG gets a line of JSON for each future.
`now` needs shield/build, `before` the older parts in shield/build-before.
Needs x86-64 Linux, root, and the nginx and OpenSSL of Ubuntu 24.04.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MISSION = ROOT / "demo/upgrade/mission.py"
# Options of `unshare`. --kill-child ends the future when `unshare` itself is killed.
NAMES = ("--mount", "--pid", "--net", "--mount-proc", "--fork", "--kill-child")
HERE = Path("/run/upgrade")                 # only this future sees it
# What demo/upgrade/setup.sh sets, and Ubuntu's own settings that matter here.
CONFIG = f"""
user www-data; worker_processes 2; pid {HERE}/pid; error_log {HERE}/error.log;
events {{ worker_connections 768; }}
http {{
  access_log off;
  server {{
    listen 127.0.0.1:443 ssl;
    ssl_certificate {HERE}/demo.crt;
    ssl_certificate_key {HERE}/demo.private;
    keepalive_timeout 1h;
    root {HERE}/html;
  }}
}}
"""


def run(*words):
    """Runs a command and ends the program with its error when it fails."""
    done = subprocess.run([str(word) for word in words], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{words[0]}: {done.stderr.strip()}")


def apart():
    """Mounts empty folders for what nginx and the shield write, and starts the network of this
    future. All of it goes away with the future."""
    for folder in ("/var/lib", "/run"):
        run("mount", "-t", "tmpfs", "-o", "mode=755", "tmpfs", folder)
    for folder in ("/var/lib/qshield", "/var/lib/nginx", HERE / "html"):
        Path(folder).mkdir(parents=True)
    run("ip", "link", "set", "lo", "up")


def start_nginx():
    """Starts nginx with a new certificate and returns its pid file.

    nginx goes to the background, so process 1 becomes its parent, as with a service."""
    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-subj", "/CN=demo",
        "-keyout", HERE / "demo.private", "-out", HERE / "demo.crt")
    (HERE / "html/index.html").write_text("a page\n")
    (HERE / "nginx.conf").write_text(CONFIG)
    run("nginx", "-c", HERE / "nginx.conf")
    file, until = HERE / "pid", time.monotonic() + 10
    while not (file.exists() and file.read_text().strip()):
        if time.monotonic() > until:
            raise SystemExit("nginx did not start")
        time.sleep(0.01)
    return file


def ask(**request):
    """Sends one request to the checker and returns the reply."""
    print(json.dumps(request), flush=True)
    return json.loads(sys.stdin.readline())


def to_its_end(command):
    """Runs the mission and returns its output.

    We are process 1 here, so we must collect every process that ends. Else a dead nginx
    would stay in the list of processes, which does not happen in a machine."""
    child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
    while True:
        pid, status = os.wait()
        if pid == child.pid:
            child.returncode = os.waitstatus_to_exitcode(status)
            break
    if child.returncode:
        raise SystemExit(f"the mission ended with {child.returncode}, without a verdict")
    return child.stdout.read()


def one(how, steps, log=None):
    """Runs one future inside its own namespaces, from the fresh nginx to the verdict."""
    apart()
    file = start_nginx()
    number = ask(cmd="DRAW", model="kill")["outcome"]
    passed, note = json.loads(to_its_end(
        [sys.executable, "-B", str(MISSION), "given", str(file), steps, str(number), how]))
    if log:
        line = json.dumps({"answer": str(number), "state": "passed" if passed else "failed", "note": note})
        with open(log, "a", encoding="utf-8") as out:     # one write, so lines never mix
            out.write(line + "\n")
    print(json.dumps({"cmd": "VERDICT", "result": "pass" if passed else "fail", "note": note}), flush=True)


def main(words):
    """Starts itself again through `unshare`, which gives the future its own files, processes and
    network. With --inside it is already there and runs the future."""
    inside = words[:1] == ["--inside"]
    how, steps, *log = words[inside:]
    if how not in ("now", "before") or len(log) > 1:
        raise SystemExit(__doc__)
    if inside:
        return one(how, steps, *log)
    if os.geteuid():
        raise SystemExit("run as root: looking into nginx needs it")
    paths = [str(Path(path).resolve()) for path in (steps, *log)]
    os.execvp("unshare", ["unshare", *NAMES, sys.executable, "-B", __file__, "--inside", how, *paths])


if __name__ == "__main__":
    main(sys.argv[1:])
