"""The one who asks for a change: begin, change each copy, then commit or abort.

It is a program of its own, so that a trial can kill it at any moment. It keeps nothing. A
second one with the same key must find the same change and bring it to its end, so each step
here can be done again. Each call is noted in FOLDER/calls when it starts, and when it ends.

usage: caller.py FOLDER WHO KEY commit|abort ripple|named LIMIT MACHINE... -- COMMAND
ripple: Virtax itself finds the machines that nobody named. named: it is off.
LIMIT: the seconds after which Virtax cancels a change that is not decided.
COMMAND runs in the copy of each named machine. VX names the program `vx`. While the file
FOLDER/stop-changed is there, it waits before the commit, and says so.
Exit code: that of `vx change commit`, or of `vx change abort`. 2: not known yet. Of these only
0 and 1 say how a commit ended. Any other code says nothing.
"""
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

VX = os.environ.get("VX", "vx")
UNKNOWN = 2
OPEN_WITHIN = 60     # seconds until the change must be open for the caller


class Caller:
    def __init__(self, folder, who):
        self.folder, self.who = Path(folder), who

    def note(self, **more):
        with open(self.folder / "calls", "a", encoding="utf-8") as file:
            file.write(json.dumps({"who": self.who, **more}) + "\n")

    def vx(self, call, *words, seconds=100):
        """One call of `vx change`. Returns its exit code and the JSON that it printed, or {}."""
        print("$ vx change", shlex.join((call, *words)), flush=True)       # before the clock of the call
        begun = time.monotonic_ns()
        self.note(call=call, t0=begun)
        try:
            done = subprocess.run([VX, "change", call, *words], stdout=subprocess.PIPE, text=True, timeout=seconds,
                                  stdin=subprocess.DEVNULL, check=False)
            code, said = done.returncode, done.stdout
        except subprocess.TimeoutExpired:
            code, said = UNKNOWN, ""
        try:
            row = json.loads(said)
        except ValueError:
            row = {}
        row = row if isinstance(row, dict) else {}
        self.note(call=call, t0=begun, t1=time.monotonic_ns(), exit=code, state=row.get("state"), id=row.get("id"))
        print(f"  {self.who}: exit {code}{f', {row['state']}' if row.get('state') else ''}", flush=True)
        return code, row

    def until_open(self, change):
        """Waits while machines are held and copied. Returns the state, or None."""
        end = time.monotonic() + OPEN_WITHIN
        while time.monotonic() < end:
            state = self.vx("status", change, "--json", seconds=20)[1].get("state")
            if state not in (None, "holding"):
                return state
            time.sleep(0.1)
        return None

    def wait_for_the_lab(self):
        """The copies are changed. The lab may want to do something before the commit."""
        (self.folder / "at-changed").touch()
        while (self.folder / "stop-changed").exists():
            time.sleep(0.01)


def main(words):
    split = words.index("--")
    (folder, who, key, asked, how, limit, *machines), command = words[:split], words[split + 1:]
    caller = Caller(folder, who)
    change = caller.vx("begin", *machines, *(["--ripple"] if how == "ripple" else []), "--limit", limit, "--key", key, "--json")[1].get("id")
    state = change and caller.until_open(change)
    if not state:
        return UNKNOWN
    if state == "open":
        for machine in machines:
            if caller.vx("exec", change, machine, "--", *command)[0]:
                return UNKNOWN                  # the next caller tries again
        state = caller.until_open(change)       # a machine that joined had to be copied first
        if state == "open":
            caller.wait_for_the_lab()
    # A change that has ended already still answers: this is how a second caller hears of it.
    return caller.vx("abort" if asked == "abort" and state in ("open", "aborted") else "commit", change)[0]


if __name__ == "__main__":
    if "--" not in sys.argv or len(sys.argv) < 10:
        sys.exit(__doc__[__doc__.index("usage:"):])
    sys.exit(main(sys.argv[1:]))
