"""Starts runs on this server's cluster, and finds those there are."""

from __future__ import annotations

import json
import logging
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import record

ROOT = Path(__file__).resolve().parent.parent
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,60}")
log = logging.getLogger("app")


class NotAllowed(Exception):
    """What was asked for is not one of the things the app does."""


@dataclass(frozen=True)
class Program:
    title: str
    question: str
    folder: str
    argument: str = ""
    models: bool = False
    exact: str = ""  # the failure rate known from the theory
    because: str = ""  # why a future of it fails
    draw: str = "These errors happen:"


PROGRAMS = {
    "teleport": Program("Teleportation", "Does the state arrive right, whatever the qubits are measured as?",
                        "teleport", "right", exact="0"),
    "teleport-bug": Program("Teleportation with a bug",
                            "One correction is left out. How often is the state wrong?",
                            "teleport", "wrong", exact="1/4",
                            because="This result needed the correction that was left out, so the state arrived wrong."),
    "vote": Program("Rare memory errors",
                    "60 bits are each kept three times. How often do two copies of a bit flip?", "vote", models=True,
                    exact="0.000179864", draw="Stored copies that flip:",
                    because="Two of the three copies of one bit flipped, so the majority was wrong."),
}


class Runs:
    def __init__(self, folder: Path, module: Path | None) -> None:
        self.folder, self.module = folder, module
        self._lock = threading.Lock()
        self._active: tuple[str, subprocess.Popen[bytes]] | None = None
        folder.mkdir(parents=True, exist_ok=True)

    def names(self) -> list[dict[str, object]]:
        """Newest first."""
        found = {path.parent.name: json.loads(path.read_text()) for path in self.folder.glob("*/about.json")}
        return [{"name": name, "title": about["title"], "began": about["began"]}
                for name, about in sorted(found.items(), key=lambda run: -run[1]["began"])]

    def active(self) -> str | None:
        return self._active[0] if self._active and self._active[1].poll() is None else None

    def start(self, program: str, worlds: int, parallel: int) -> str:
        """Starts one run, if none is going on."""
        if self.module is None:
            raise NotAllowed("this app only shows runs: start it with --driver to make new ones")
        chosen = PROGRAMS.get(program)
        if chosen is None or not 1 <= worlds <= 5000 or not 1 <= parallel <= 32:
            raise NotAllowed("no such program, or a number out of range")
        with self._lock:
            if self.active():
                raise NotAllowed("a run is going on")
            name = f"{program}-{time.strftime('%m%d-%H%M%S')}"
            run = self.folder / name
            run.mkdir()
            about = {"program": program, "title": chosen.title,
                     "question": chosen.question, "exact": chosen.exact,
                     "worlds": worlds, "parallel": parallel, "began": time.time()}
            (run / "about.json").write_text(json.dumps(about))
            with (run / "output").open("wb") as output:
                child = subprocess.Popen(
                    [ROOT / "scripts/run-program.sh", self.module, run, chosen.folder,
                     chosen.argument, str(worlds), str(parallel), "models" if chosen.models else ""],
                    stdout=output, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            self._active = (name, child)
        threading.Thread(target=self._follow, args=(run, child), daemon=True).start()
        return name

    def _follow(self, run: Path, child: subprocess.Popen[bytes]) -> None:
        """Notes which server each machine is on, until the run ends."""
        places: dict[str, str] = {}
        while child.poll() is None:
            places.update(_places())
            _replace(run / "places.json", places)
            time.sleep(0.1)
        about = json.loads((run / "about.json").read_text())
        _replace(run / "about.json", about | {"ended": time.time(), "failed_to_run": child.returncode != 0})

    def show(self, name: str) -> dict[str, object]:
        """All there is to know of a run."""
        run = self.folder / name
        if not NAME.fullmatch(name) or not (run / "about.json").is_file():
            raise NotAllowed("there is no such run")
        places = json.loads(_text(run / "places.json") or "{}")
        about = json.loads((run / "about.json").read_text())
        program = PROGRAMS.get(about.get("program", ""), Program("", "", ""))
        about |= {"because": program.because, "draw": program.draw}
        shown: dict[str, object] = {
            "name": name, "active": name == self.active(), "now": time.time(), "about": about,
            # Its script ends well only once the independent checker agrees.
            "checked": about.get("failed_to_run") is False}
        ledger = run / "run.db"
        if ledger.exists():
            shown |= record.read(ledger, places)
        if about.get("failed_to_run"):
            shown["output"] = _text(run / "output")[-1500:]
        return shown


def servers() -> list[dict[str, object]]:
    """The cluster's servers, and whether each is alive; none where there is no cluster."""
    nodes = _vx("node", "list")
    return [{"name": node["name"], "health": node.get("health")} for node in nodes.get("nodes", [])
            if node.get("kind") == "worker"]


def _places() -> dict[str, str]:
    return {machine["id"]: machine["on"] for machine in _vx("machine", "list").get("machines", [])
            if machine.get("on")}


def _vx(*words: str) -> dict[str, list[dict[str, object]]]:
    try:
        done = subprocess.run(["vx", *words, "--json"], capture_output=True, text=True,
                              timeout=10, check=True)
        return json.loads(done.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        log.info("vx %s: %s", " ".join(words), error)
        return {}


def _text(path: Path) -> str:
    return path.read_text(errors="replace") if path.exists() else ""


def _replace(path: Path, value: object) -> None:
    """Whole or not at all, for who reads it at the same time."""
    new = path.with_suffix(".new")
    new.write_text(json.dumps(value))
    new.replace(path)
