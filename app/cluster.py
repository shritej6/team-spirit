"""What the app asks of the Virtax cluster, through Virtax's own program `vx`."""

from __future__ import annotations

import json
import logging
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEPT = "kept-"  # the engine names a failed machine this when it leaves it running
MOST_SECONDS = 10  # for one command in a machine
PATIENCE = MOST_SECONDS + 5  # for `vx` itself, which ends the command after MOST_SECONDS
MOST_TEXT = 20_000  # letters of a command's output that the page gets
MOST_BYTES = 4 * MOST_TEXT + 5000  # a letter has up to 4 bytes. The rest is for the name of a folder
# The shell gets the folder as $1 and the command as $2, so nothing in them can change
# this line. After the output come a byte 1 and the folder that the command ended in.
# The next command begins in that folder.
SHELL = 'cd "$1" 2>/dev/null; eval "$2"; code=$?; printf "\\001%s" "$PWD"; exit $code'
log = logging.getLogger("app")


def vx(*words: str) -> dict[str, list[dict[str, object]]]:
    """The JSON answer of one `vx` command. Empty, with a line in the log, when it fails or is late."""
    try:
        done = subprocess.run(["vx", *words, "--json"], capture_output=True, text=True,
                              timeout=10, check=True)
        return json.loads(done.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        log.info("vx %s: %s", " ".join(words), error)
        return {}


def servers() -> list[dict[str, object]]:
    """The cluster's servers, and whether each is alive; none where there is no cluster."""
    return [{"name": node["name"], "health": node.get("health"), "address": node.get("at")}
            for node in vx("node", "list").get("members", []) if node.get("kind") == "worker"]


class Machines:
    """The machines of the cluster. An answer is kept for a moment, because asking takes time."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._found: list[dict[str, object]] = []
        self._at = float("-inf")

    def _all(self, age: float) -> list[dict[str, object]]:
        """The machines, asked for again when the last answer is older than `age` seconds."""
        with self._lock:
            if time.monotonic() - self._at > age:
                self._found, self._at = vx("machine", "list").get("machines", []), time.monotonic()
            return self._found

    def places(self) -> dict[str, str]:
        """The server of each machine, always asked for anew."""
        return {str(one["id"]): str(one["on"]) for one in self._all(0) if one.get("on")}

    def kept(self) -> set[str]:
        """The failed machines that still run."""
        return {str(one["id"]) for one in self._all(1)
                if str(one.get("name") or "").startswith(KEPT) and one.get("phase") == "running"}


def _last_of(words: list[str]) -> tuple[bytes, int]:
    """The last MOST_BYTES that a command writes, and its exit code. A machine may write
    without end, so no more is ever held. TimeoutExpired after PATIENCE seconds."""
    late = threading.Event()
    with subprocess.Popen(words, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        timer = threading.Timer(PATIENCE, lambda: (late.set(), child.kill()))
        timer.start()
        try:
            last = b""
            while more := child.stdout.read1(1 << 16):
                last = (last + more)[-MOST_BYTES:]
            code = child.wait()
        finally:
            timer.cancel()
    if late.is_set():
        raise subprocess.TimeoutExpired(words, PATIENCE)
    return last, code


def inside(machine: str, command: str, folder: str) -> dict[str, object]:
    """Runs a command in a machine. Gives the end of its output, its exit code and its last folder."""
    words = ["vx", "machine", "exec", machine, "--no-terminal", "--timeout", f"{MOST_SECONDS}s", "--",
             "sh", "-c", SHELL, "sh", folder, command]
    data, code = _last_of(words)
    text, mark, ended = data.decode(errors="replace").rpartition("\x01")
    if not mark:  # the command was stopped before it could write its folder
        text, ended = ended, folder
    return {"output": text[-MOST_TEXT:], "code": code, "folder": ended.strip() or "/"}


def cut_power(address: str) -> None:
    """Restarts the server at this address at once. It cannot answer, so nothing says whether it did."""
    subprocess.run([ROOT / "scripts/cut-power.sh", address], stdin=subprocess.DEVNULL,
                   timeout=30, check=False)
