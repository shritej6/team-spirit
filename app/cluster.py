"""What the app asks of the cluster, through `vx`."""

from __future__ import annotations

import json
import logging
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEPT = "kept-"  # the engine names a failed machine this when it leaves it running
MOST_SECONDS = 10
MOST_TEXT = 20_000
# The command is a word of its own, so nothing in it can change this line. After
# it comes the folder that it ended in, for the next one to begin there.
SHELL = 'cd "$1" 2>/dev/null; eval "$2"; code=$?; printf "\\001%s" "$PWD"; exit $code'
log = logging.getLogger("app")


def vx(*words: str) -> dict[str, list[dict[str, object]]]:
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
    """The machines there are now, asked for at most once in a while."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._found: list[dict[str, object]] = []
        self._at = float("-inf")

    def _all(self, age: float) -> list[dict[str, object]]:
        with self._lock:
            if time.monotonic() - self._at > age:
                self._found, self._at = vx("machine", "list").get("machines", []), time.monotonic()
            return self._found

    def places(self) -> dict[str, str]:
        return {str(one["id"]): str(one["on"]) for one in self._all(0) if one.get("on")}

    def kept(self) -> set[str]:
        """The failed machines that still run."""
        return {str(one["id"]) for one in self._all(1)
                if str(one.get("name") or "").startswith(KEPT) and one.get("phase") == "running"}


def inside(machine: str, command: str, folder: str) -> dict[str, object]:
    """Runs a command in a machine: what it wrote, its exit code and its folder."""
    done = subprocess.run(
        ["vx", "machine", "exec", machine, "--no-terminal", "--timeout", f"{MOST_SECONDS}s", "--",
         "sh", "-c", SHELL, "sh", folder, command],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=MOST_SECONDS + 5, check=False)
    text, mark, ended = done.stdout.decode(errors="replace").rpartition("\x01")
    if not mark:  # it was ended before its last line
        text, ended = ended, folder
    return {"output": text[-MOST_TEXT:], "code": done.returncode, "folder": ended.strip() or "/"}


def cut_power(address: str) -> None:
    subprocess.run([ROOT / "scripts/cut-power.sh", address], stdin=subprocess.DEVNULL,
                   timeout=30, check=False)
