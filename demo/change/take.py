"""Records `vx change` in a real terminal while a server stands still, for the film. Not a test.

Two machines, web and orders, change together on one of the two servers of servers.sh. The other
server has no part in the change and is taken away by lose.sh. The commands are typed by this
program into a bash, and all that the terminal shows is kept with its time, as asciinema does.

usage: take.py FOLDER IMAGE
Writes for each loss (worker, freeze) FOLDER/LOSS.cast, and prints it, packed, as one line of JSON.
"""
import base64
import fcntl
import gzip
import json
import os
import pty
import re
import select
import struct
import subprocess
import sys
import termios
import time
from pathlib import Path

from enforced import HERE, PORT, PROGRAM, TO, Broken, vx

WIDE, HIGH = 100, 30
# What is ready in the terminal before the first command: how to ask a machine from outside,
# and the program that gives a copy its new version.
READY = """
PS1='$ '; PROMPT_COMMAND='echo $? >>"$CODES"'; HISTFILE=
bind 'set enable-bracketed-paste off'
NEW="{new}"
ask() {{ sudo ip netns exec ts-client curl -s --max-time 10 "http://${{!1}}/"; echo; }}
"""


class Terminal:
    """A bash in a terminal of its own, and everything that it shows, with the time."""

    def __init__(self, folder, doors):
        ready, self.codes = folder / "ready.sh", folder / "codes"
        ready.write_text(READY.format(new=TO.replace('"', '\\"')), encoding="utf-8")
        self.codes.write_text("", encoding="utf-8")
        self.events, self.began = [], time.monotonic()
        self.pid, self.screen = pty.fork()
        if not self.pid:
            os.environ |= doors | {"CODES": str(self.codes), "TERM": "xterm-256color"}
            os.execvp("bash", ["bash", "--noprofile", "--rcfile", str(ready), "-i"])
        fcntl.ioctl(self.screen, termios.TIOCSWINSZ, struct.pack("HHHH", HIGH, WIDE, 0, 0))
        self.prompt(1, 20)

    def read(self, seconds):
        """Keeps what the terminal shows in the next moment."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if select.select([self.screen], [], [], left)[0]:
                shown = os.read(self.screen, 65536).decode(errors="replace")
                self.events.append([round(time.monotonic() - self.began, 3), "o", shown])

    def prompt(self, many, seconds):
        """Waits until the terminal asks for the next command, and returns the last exit code."""
        end = time.monotonic() + seconds
        while len(codes := self.codes.read_text(encoding="utf-8").split()) < many:
            if time.monotonic() > end:
                raise Broken(f"no prompt in {seconds} s: {self.text()[-800:]}")
            self.read(0.1)
        self.read(0.5)
        return int(codes[-1])

    def types(self, command, seconds=150):
        """Types a command, and returns its exit code once it has ended."""
        many = len(self.codes.read_text(encoding="utf-8").split())
        for letter in command:
            os.write(self.screen, letter.encode())
            self.read(0.03)
        os.write(self.screen, b"\n")
        code = self.prompt(many + 1, seconds)
        self.read(1)
        return code

    def text(self):
        """What was shown, without colours."""
        return re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", "".join(event[2] for event in self.events))

    def end(self):
        os.close(self.screen)
        os.waitpid(self.pid, 0)


def machines(image):
    """web and orders on one server, and stock, which has no part in the change, on the other: a
    copy goes to the server with more room, so stock takes the room there. Returns the doors."""
    base = vx("disk", "from-image", image, "--architecture", "x86-64", "--name", "base", "--json")[1]["id"]
    vx("disk", "wait", base, seconds=300)
    net = vx("network", "create", "--name", "shop", "--json")[1]["id"]
    doors = {}
    for name, server, memory in (("stock", 1, "2G"), ("web", 0, "256M"), ("orders", 0, "256M")):
        disk = vx("disk", "copy", base, "--name", name, "--json")[1]["id"]
        vx("disk", "wait", disk)
        machine = vx("machine", "create", disk, "--name", name, "--on", f"worker-{server}", "--cpus", "1", "--memory", memory,
                     "--net", f"eth0={net}", "--wait", "--json", "--", "python3", "-u", "-c", PROGRAM)[1]["id"]
        if name == "stock":
            continue
        port = vx("port", "allocate", "ports", "tcp", "--name", name, "--to", f"{machine}:eth0:{PORT}", "--json")[1]
        doors[name] = f"{port['address'].partition('/')[0]}:{port['port']}"
    return doors


def take(folder, doors, loss, version):
    """One recording, or None when both servers got a part in the change."""
    terminal = Terminal(folder, doors)
    try:
        terminal.types("ask web; ask orders")
        terminal.types("vx change begin web orders --limit 120")
        change = re.search(r"\bchg_\w+", terminal.text())
        if not change:
            raise Broken(f"no change began: {terminal.text()[-800:]}")
        change = change[0]
        seen = vx("change", "status", change, "--json", codes=(0, 1, 2))[1]
        used = {vx("machine", "get", one[key], "--json")[1].get("on") for one in seen["members"] for key in ("machine", "copy")}
        free = [number for number in (0, 1) if f"worker-{number}" not in used]
        if not free:
            print(json.dumps({"given_up": change, "members": seen["members"]}), flush=True)
            vx("change", "abort", change)
            return None
        for name in doors:
            if terminal.types(f'vx change exec {change} {name} -- python3 -c "$NEW" {version}'):
                raise Broken(f"no new version: {terminal.text()[-800:]}")
        lose = f"demo/change/lose.sh {loss} {free[0]}"
        terminal.types(f"{lose} off")
        try:
            codes = [terminal.types(f"vx change commit {change}")]
            terminal.types("echo $?")
            codes.append(terminal.types(f"vx change status {change}"))
        finally:
            terminal.types(f"{lose} on", 240)
        codes.append(terminal.types(f"vx change commit {change}"))
        terminal.types("echo $?")
        terminal.types("ask web; ask orders")
        good = codes == [2, 2, 0] and f"worker-{free[0]}" in terminal.text()
        return {"loss": loss, "codes": codes, "good": good, "events": terminal.events, "text": terminal.text()}
    finally:
        terminal.end()


def main(words):
    if len(words) != 2:
        print(__doc__[__doc__.index("usage:"):].split("\n", 1)[0], file=sys.stderr)
        return 2
    folder = Path(words[0]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    os.chdir(HERE.parents[1])
    doors, version, good = machines(words[1]), 1, True
    for name, door in doors.items():      # the first answer may take a while
        subprocess.run(["sudo", "ip", "netns", "exec", "ts-client", "curl", "-s", "-o", "/dev/null", "--retry", "60",
                        "--retry-delay", "1", "--retry-all-errors", f"http://{door}/"], check=True, timeout=180)
    for loss in ("worker", "freeze"):
        for _ in range(5):
            version += 1
            if kept := take(folder, doors, loss, version):
                break
        else:
            raise Broken("both servers had a part in the change, five times")
        head = {"version": 2, "width": WIDE, "height": HIGH, "timestamp": int(time.time()), "env": {"TERM": "xterm-256color"}}
        cast = "".join(json.dumps(line) + "\n" for line in [head, *kept["events"]])
        (folder / f"{loss}.cast").write_text(cast, encoding="utf-8")
        print(kept["text"].replace("\r\n", "\n"), flush=True)
        print(json.dumps({"loss": loss, "codes": kept["codes"], "good": kept["good"],
                          "cast": base64.b64encode(gzip.compress(cast.encode())).decode()}), flush=True)
        good &= kept["good"]
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
