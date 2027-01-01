"""A stage for the scripts: `vx`, `sudo`, `uname` and the engine only pretend."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# The engine waits until it is stopped, and says which signal it was. `clear` only notes that it was asked.
# With a file `ends` it ends at once instead: {"code": its exit code, "totals": what it prints, "worlds": its export}.
ENGINE = """import json, os, signal, sys, time
folder, words = os.environ["FAKE_VX"], sys.argv[1:]
def note(text):
    with open(folder + "/engine", "a") as file: file.write(text + "\\n")
ledger = words[words.index("--ledger") + 1]
ends = json.load(open(folder + "/ends")) if os.path.exists(folder + "/ends") else None
if words[0] != "explore":
    note(words[0] + " " + os.path.basename(ledger))
    if ends and words[0] == "export": print("\\n".join(map(json.dumps, ends["worlds"])))
    sys.exit()
open(ledger, "w").close()
if ends:
    print(json.dumps(ends["totals"])); sys.exit(ends["code"])
def stopped(number, _):
    note("stopped by " + signal.Signals(number).name); sys.exit(130)
if signal.getsignal(signal.SIGINT) != signal.SIG_IGN: signal.signal(signal.SIGINT, stopped)
note("pid %d" % os.getpid())
time.sleep(30)
"""
TOOLS = {
    "vx": f'exec "{sys.executable}" "{HERE}/fake_vx.py" "$@"',
    "uname": "echo x86_64",
    "insmod": "exit 0",  # in a machine that fake_vx.py lets load the driver
    "date": "echo 1",  # a Mac's date knows no %N
    "sudo": 'while [[ "${1:-}" == -* ]]; do shift; done; exec "$@"',
    "python3": f'if [ "${{1:-}} ${{2:-}}" = "-m engine" ]; then shift 2; exec "{sys.executable}" "$FAKE_VX/engine.py" "$@"; fi\n'
               f'exec "{sys.executable}" "$@"',
}


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class Stage(unittest.TestCase):
    def setUp(self):
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        self.folder = Path(made.name)
        tools = self.folder / "tools"
        tools.mkdir()
        for name, text in TOOLS.items():
            (tools / name).write_text(f"#!/bin/bash\n{text}\n")
            (tools / name).chmod(0o755)
        (self.folder / "engine.py").write_text(ENGINE)
        (self.folder / "qpu.ko").write_bytes(b"driver")
        (self.folder / "tmp").mkdir()
        self.env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "FAKE_VX": str(self.folder),
                    "VIRTAX_API": "x", "VIRTAX_API_KEY": "x", "TMPDIR": str(self.folder / "tmp")}
        for kind in ("network create", "disk from-image x", "machine create disk-1"):  # somebody else's
            subprocess.run([tools / "vx", *kind.split(), "--name", "m"], env=self.env, check=True)
        self.others = self.there()
        (self.folder / "calls").unlink()
        # A child ignores Ctrl-C if its parent does, as a test in the background may.
        before = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, before)

    def there(self):
        return [thing["id"] for thing in json.loads((self.folder / "things").read_text())]

    def plan(self, what, call):
        (self.folder / what).write_text(call)

    def begin(self, script, *words, **env):
        return subprocess.Popen([ROOT / "scripts" / script, *map(str, words)], start_new_session=True, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**self.env, **env})

    def run_it(self, script, *words, **env):
        process = self.begin(script, *words, **env)
        out, said = process.communicate(timeout=60)
        return process.returncode, out, said

    def until(self, name):
        """Waits for a file in the folder, and returns what is in it."""
        end = time.monotonic() + 20
        while not (self.folder / name).exists():
            self.assertLess(time.monotonic(), end, f"{name} never came")
            time.sleep(0.02)
        return (self.folder / name).read_text()

    def stop(self, process, number=signal.SIGINT):
        """As a terminal does: to the script and to all that it runs."""
        os.killpg(process.pid, number)
        out, said = process.communicate(timeout=60)
        return process.returncode, out, said

    def engine(self):
        """What the engine noted."""
        path = self.folder / "engine"
        return path.read_text().splitlines() if path.exists() else []
