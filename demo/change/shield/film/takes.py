"""Records three takes of the site in a real terminal, for the film. They are no test: trials.py is.

usage: takes.py FOLDER CUSTOMER NAME=MACHINE=HOST:PORT NAME=MACHINE=HOST:PORT
The two are the machines a and b of the site, with the name, the id and the public address of each.
`vx change` takes names and `vx machine exec` takes ids, so the script is called with $A and $B.
A shell runs in a terminal of its own, and each command is typed into it. Nothing that it
prints is changed. FOLDER gets for each take NAME.cast, which asciinema plays, and NAME.txt,
the same without colours, each line with the second at which it was there:
  script  switch.sh is killed between the two machines
  change  together.sh is killed at the same place, and the change is then given up
  whole   one change from begin to commit
Before `script` and before `change` both machines are put back to the old key exchange.
"""
import json
import os
import pty
import re
import select
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import trials  # noqa: E402

WIDTH, HEIGHT = 90, 24
PROMPT, PATIENCE = "$ ", 60
KEY, READ = 0.03, 1.2                     # seconds for a key, and to read an answer before the next command
CODES = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\x1b[=>()][0-9A-B]?")
# In both machines, so that a command is short enough to read. It runs the shield as switch.sh does.
UPGRADE = r"""cat >/usr/local/bin/upgrade <<'END'
#!/bin/sh
python3 -B /opt/shield/shield.py apply --pid "$(cat /run/nginx.pid)" |
  python3 -c 'import json, sys; now = json.load(sys.stdin); print(now["state"], now["groups"][0])'
END
chmod +x /usr/local/bin/upgrade"""


class Terminal:
    """A shell in a terminal, and what it showed: pairs of a second and a piece of text."""

    def __init__(self, more):
        self.shown, self.began = [], time.monotonic()
        self.start = tempfile.NamedTemporaryFile("w", suffix=".bashrc")
        self.start.write(f"stty cols {WIDTH} rows {HEIGHT}; PS1='{PROMPT}'; bind 'set enable-bracketed-paste off'\n")
        self.start.flush()
        pid, self.end = pty.fork()
        if pid == 0:
            os.chdir(HERE.parent)
            os.environ.update(more, TERM="xterm-256color")
            os.execvp("bash", ["bash", "--noprofile", "--rcfile", self.start.name, "-i"])
        self.wait()

    def text(self):
        return CODES.sub("", "".join(piece for _, piece in self.shown))

    def read(self, seconds):
        """Notes what is shown in this time."""
        until = time.monotonic() + seconds
        while (left := until - time.monotonic()) > 0:
            if select.select([self.end], [], [], left)[0]:
                piece = os.read(self.end, 65536).decode(errors="replace")
                self.shown.append((round(time.monotonic() - self.began, 3), piece))

    def wait(self):
        """Reads until the shell asks for the next command."""
        until = time.monotonic() + PATIENCE
        while not self.text().endswith("\n" + PROMPT) and self.text() != PROMPT:
            if time.monotonic() > until:
                raise trials.Failed(f"a command does not end: {self.text()[-300:]}")
            self.read(0.05)

    def type(self, command):
        """Types a command and waits for its end. Returns what it printed."""
        before = len(self.text())
        for key in command:
            os.write(self.end, key.encode())
            self.read(KEY)
        os.write(self.end, b"\r")
        self.read(KEY)
        self.wait()
        self.read(READ)
        return self.text()[before:]

    def save(self, folder, name):
        header = {"version": 2, "width": WIDTH, "height": HEIGHT, "title": name}
        lines = [json.dumps(header)] + [json.dumps([at, "o", piece]) for at, piece in self.shown]
        (folder / f"{name}.cast").write_text("\n".join(lines) + "\n")
        said, line = [], ""
        for at, piece in self.shown:
            *whole, rest = (line + piece).split("\n")
            said += [f"{at:8.3f}  {CODES.sub('', one).strip(chr(13))}" for one in whole]
            line = rest
        (folder / f"{name}.txt").write_text("\n".join(said) + "\n")
        os.close(self.end)


def change_id(said):
    """The id of the change in what a command printed."""
    found = re.search(r"\b(chg|change)_\w+", said)
    if not found:
        raise trials.Failed(f"no change in: {said[-300:]}")
    return found[0]


def main(folder, customer, *servers):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    names, (a, b) = zip(*(server.split("=")[:2] for server in servers))
    more = {"CUSTOMER": customer, "SERVERS": " ".join(servers), "A": a, "B": b}
    for machine in (a, b):
        trials.inside(machine, "sh", "-ec", UPGRADE)
    trials.make_old([a, b])
    terminal = Terminal(more)
    terminal.type(f"film/kill-between.py ./switch.sh $A $B 2>/dev/null")
    terminal.type("film/check.sh")
    terminal.save(folder, "script")
    trials.ended_inside([a, b])
    trials.make_old([a, b])
    terminal = Terminal(more)
    said = terminal.type(f"film/kill-between.py ./together.sh film-{os.getpid()} {" ".join(names)} 2>/dev/null")
    terminal.type(f"vx change abort {change_id(said)}")
    terminal.type("film/check.sh")
    terminal.save(folder, "change")
    terminal = Terminal(more)
    name = change_id(terminal.type(f"vx change begin {' '.join(names)}"))
    for machine in names:
        terminal.type(f"vx change exec {name} {machine} -- upgrade")
    terminal.type(f"vx change commit {name}")
    terminal.type("film/check.sh")
    terminal.save(folder, "whole")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
