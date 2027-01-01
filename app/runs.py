"""Starts runs on this server's cluster, and finds those there are."""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import subprocess
import threading
import time
from pathlib import Path

from . import cluster, incident, published, record, released
from .compare import NotComparable, compare
from .cluster import ROOT
from .going import Going
from .programs import PROGRAMS, VERSIONS, Program

NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,60}")
MOST_COMMAND = 2000
RECORDED = ROOT / "results/app"
log = logging.getLogger("app")


class NotAllowed(Exception):
    """What was asked for is not one of the things the app does."""


class Runs:
    """`second` is the server whose power the page may cut, if any."""

    def __init__(self, folder: Path, module: Path | None, second: str | None = None) -> None:
        self.folder, self.module, self.second = folder, module, second
        self._lock = threading.Lock()
        self._about = threading.Lock()
        self._machines = cluster.Machines()
        folder.mkdir(parents=True, exist_ok=True)
        self._going = Going(folder)
        if module:
            self._take_up()

    def names(self) -> list[dict[str, object]]:
        """Newest first."""
        found = {}
        for path in self.folder.glob("*/about.json"):
            try:
                found[path.parent.name] = about = json.loads(path.read_text())
                about["title"], about["began"]
            except (OSError, ValueError, KeyError, TypeError) as error:  # one bad run may not hide the others
                found.pop(path.parent.name, None)
                log.error("%s cannot be shown, its about.json is damaged: %r", path.parent.name, error)
        return [{"name": name, "title": about["title"], "began": about["began"],
                 "main": getattr(PROGRAMS.get(about.get("program", "")), "main", False)}
                for name, about in sorted(found.items(), key=lambda run: -run[1]["began"])]

    def active(self) -> str | None:
        """The run that goes on, whether this app started it or one before it."""
        return self._going.name() if self.module else None

    def start(self, program: str, worlds: int, parallel: int) -> str:
        """Starts one run, if none is going on."""
        if self.module is None:
            raise NotAllowed("this app only shows runs: start it with --driver to make new ones")
        chosen = PROGRAMS.get(program)
        if chosen is None or chosen.recorded or not 1 <= worlds <= 5000 or not 1 <= parallel <= 32:
            raise NotAllowed("no such program, or a number out of range")
        with self._lock:
            name = f"{program}-{time.strftime('%m%d-%H%M%S')}"
            going = self._going.begin(name)
            if going is None:
                raise NotAllowed("a run is going on")
            run = self.folder / name
            with going:
                run.mkdir()
                _replace(run / "about.json", {
                    "program": program, "title": chosen.title, "question": chosen.question,
                    "exact": chosen.exact, "worlds": worlds, "parallel": parallel, "began": time.time(),
                    "tested": released.tested(program)})
                child = self._begin(run, chosen, [str(worlds), str(parallel)], going.fileno())
        threading.Thread(target=self._follow, args=(run, child), daemon=True).start()
        return name

    def _begin(self, run: Path, chosen: Program, numbers: list[str], going: int) -> subprocess.Popen[bytes]:
        with (run / "output").open("wb") as output:
            return subprocess.Popen(
                [ROOT / "scripts/run-program.sh", self.module, run, chosen.folder, chosen.argument, *numbers],
                stdout=output, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, pass_fds=[going])

    def _take_up(self) -> None:
        """Follows the last run to its end, if the app before this one could not."""
        about = self.folder / (self._going.last() or "none") / "about.json"
        try:
            open_still = about.is_file() and "failed_to_run" not in json.loads(about.read_text())
        except ValueError:  # names() says which run is damaged
            return
        if open_still:
            threading.Thread(target=self._follow, args=(about.parent, None), daemon=True).start()

    def _follow(self, run: Path, child: subprocess.Popen[bytes] | None) -> None:
        """Notes which server each machine is on, until the run ends."""
        places: dict[str, str] = json.loads(_text(run / "places.json") or "{}")
        ended = _last_written(run)
        while child.poll() is None if child else self.active() == run.name:
            places.update(self._machines.places())
            _replace(run / "places.json", places)
            time.sleep(0.1)
            ended = time.time()
        # Of a run that another app started there is no exit code. Its last step is the checker's yes.
        good = child.returncode == 0 if child else bool(_text(run / "run.checked").strip())
        self._note(run, ended=ended, failed_to_run=not good)
        try:
            _replace(run / "release.json", released.own(run))
        except (OSError, ValueError, KeyError):
            log.exception("no decision about %s", run.name)
        self._keep_what_is_inside(run)

    def _keep_what_is_inside(self, run: Path) -> None:
        """Asks the failed machines the mission's questions, for when they are gone."""
        shown, seen = self.show(run.name), {}
        for world in shown.get("worlds", []):
            if world["kept"]:
                try:
                    seen[world["name"]] = {title: cluster.inside(world["machine"], command, "/")["output"]
                                           for title, command in shown["about"]["look"].items()}
                except subprocess.TimeoutExpired:
                    log.warning("the machine of %s did not answer, so nothing of it is kept", world["name"])
        if seen:
            _replace(run / "inside.json", seen)

    def _note(self, run: Path, **more: object) -> None:
        with self._about:
            about = json.loads((run / "about.json").read_text())
            _replace(run / "about.json", about | more)

    def cut(self) -> dict[str, object]:
        """Cuts the power of the second server, once in a run."""
        name = self.active()
        if self.second is None or name is None:
            raise NotAllowed("power can only be cut in a run, with --second SERVER")
        run = self.folder / name
        ledger = run / "run.db"
        address = next((one["address"] for one in cluster.servers() if one["name"] == self.second), None)
        if not address or not ledger.exists():
            raise NotAllowed("there is no such server, or no future has started")
        with self._lock:
            if "cut" in json.loads((run / "about.json").read_text()):
                raise NotAllowed("its power was cut already")
            cut = {"server": self.second, "at": time.time(), "order": record.started(ledger)}
            self._note(run, cut=cut)
        log.info("cutting the power of %s", self.second)
        cluster.cut_power(str(address))
        return cut

    def inside(self, name: str, world: str, command: str, folder: str) -> dict[str, object]:
        """Runs a command in the machine of a failed world that was kept."""
        found = next((one for one in self.show(name).get("worlds", []) if one["name"] == world), None)
        if found is None or not found["kept"]:
            raise NotAllowed("the machine of this future is gone")
        if not 0 < len(command) <= MOST_COMMAND or not folder.startswith("/") or len(folder) > MOST_COMMAND:
            raise NotAllowed("the command is empty or too long")
        try:
            return cluster.inside(found["machine"], command, folder)
        except subprocess.TimeoutExpired as error:
            raise NotAllowed("the machine did not answer") from error

    def other_version(self, name: str) -> tuple[str, str] | None:
        """The runs to compare for this one, before and after: with the last
        version of its program, or for a run of that, with the first."""
        program = json.loads((self.folder / name / "about.json").read_text()).get("program")
        family = next((family for family in VERSIONS if program in family), None)
        if family is None:
            return None
        wanted = family[0] if program == family[-1] else family[-1]
        for other in self.names():
            about = json.loads((self.folder / other["name"] / "about.json").read_text())
            if about.get("program") == wanted and about.get("failed_to_run") is False:
                return (other["name"], name) if program == family[-1] else (name, other["name"])
        return None

    def compare(self, name: str) -> dict[str, object]:
        """This run and another version's, future by future."""
        if not NAME.fullmatch(name) or not (self.folder / name / "about.json").is_file():
            raise NotAllowed("there is no such run")
        pair = self.other_version(name)
        if pair is None or name == self.active():
            raise NotAllowed("there is no run to compare this one with")
        try:
            return compare(*(self.folder / one for one in pair))
        except NotComparable as error:
            raise NotAllowed(str(error)) from error

    def _release(self, run: Path, program: str) -> dict[str, object] | None:
        """The decision about this run, and apart from it the one about another run of the same test."""
        if self.folder != RECORDED:
            made = json.loads(_text(run / "release.json") or "null")
            return {"own": made, "reference": None} if made else None
        known = released.read()
        made = known["runs"].get(run.name)
        return {"own": made, "reference": known["references"].get(program)} if made else None

    def report(self, name: str, world: str) -> dict[str, object]:
        """What is known of one failed future, and how well."""
        if not NAME.fullmatch(name) or not (self.folder / name / "about.json").is_file():
            raise NotAllowed("there is no such run")
        try:
            return incident.report(self.folder / name, world)
        except (incident.NoReport, OSError, sqlite3.Error, KeyError, ValueError) as error:
            raise NotAllowed(f"there is no report of this future: {error}") from error

    def show(self, name: str) -> dict[str, object]:
        """All there is to know of a run."""
        run = self.folder / name
        if not NAME.fullmatch(name) or not (run / "about.json").is_file():
            raise NotAllowed("there is no such run")
        places = json.loads(_text(run / "places.json") or "{}")
        about = json.loads((run / "about.json").read_text())
        program = PROGRAMS.get(about.get("program", ""), Program("", "", ""))
        about |= {"because": program.because, "draw": program.draw, "steps": program.steps, "look": program.look,
                  "means": program.means, "events": program.events, "caution": program.caution}
        shown: dict[str, object] = {
            "name": name, "active": name == self.active(), "now": time.time(), "about": about,
            # Its script ends well only once the independent checker agrees.
            "checked": about.get("failed_to_run") is False}
        shown["comparable"] = shown["checked"] and self.other_version(name) is not None
        steps = json.loads(_text(run / "steps.json") or "null")
        shown["release"] = self._release(run, about.get("program", ""))
        about["most"] = about.get("worlds", 0) if steps is None else len(steps) + 1
        ledger = run / "run.db"
        if ledger.exists():
            shown |= record.read(ledger, places, self._machines.kept() if self.module else set())
            seen = json.loads(_text(run / "inside.json") or "{}")
            again = published.again(name) if self.folder == RECORDED else {}
            for world in shown["worlds"]:
                if world["answer"] in again:
                    world["again"] = again[world["answer"]]
                if world["name"] in seen:
                    world["seen"] = seen[world["name"]]
        if about.get("failed_to_run"):
            shown["output"] = _text(run / "output")[-1500:]
        return shown


def _text(path: Path) -> str:
    return path.read_text(errors="replace") if path.exists() else ""


def _last_written(run: Path) -> float:
    """When a run wrote something last; the app's own notes do not count."""
    return max((path.stat().st_mtime for path in run.iterdir() if path.suffix != ".json"), default=time.time())


def _replace(path: Path, value: object) -> None:
    """Whole or not at all, for who reads it at the same time."""
    new = path.with_suffix(".new")
    new.write_text(json.dumps(value))
    new.replace(path)
