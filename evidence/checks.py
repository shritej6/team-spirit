"""Every check of a package. Each gives passed, failed or not done, and says why.

`repeated` can also give `varies`. The checks use the independent checker (checker/) for
all calculations, and no code of the engine.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from checker import ledger, replay

from . import level, package, private
from .package import MODELS, RECORDS, STEPS, VARIES, Unsound, need

ROOT = Path(__file__).resolve().parent.parent
MOST_TEXT = 4096            # the longest text that the device takes
NOT_REPEATED = "give the program to run every future again without Virtax"
# What demo/upgrade/mission.py notes when nobody was cut off. Older runs have no counts.
ALL_WELL = re.compile(r"nobody cut off(?: \((?P<counts>[^()]*)\))?")
COUNTS = re.compile(r"(\d+) of (\d+)")
NO_ANSWER = {"input", "model", "stopped", "time", "output"}    # what stopped the checker, in its own words


class NotDone(Exception):
    """This check cannot be done on this package."""


class Varies(Exception):
    """A future ends otherwise from time to time, so its result is neither right nor wrong."""


@dataclass
class Case:
    """What the checks look at. `worlds` and `result` are filled by the check `records`."""

    manifest: dict
    files: dict[str, bytes]
    program: list[str] = field(default_factory=list)
    parallel: int = 1           # futures to repeat at one time
    worlds: dict[str, ledger.World] = field(default_factory=dict)
    result: ledger.Totals | None = None

    def lines(self) -> list[str]:
        """The records, one in each line of text."""
        return self.files[RECORDS].decode("utf-8").removesuffix("\n").split("\n")


def records(case: Case) -> str:
    """Reads the records with the checker, which refuses a double one or one without its parent."""
    worlds = ledger.read(case.lines())
    case.result, case.worlds = ledger.totals(worlds), worlds
    return f"{len(worlds)} records, none double, and every parent is there"


def totals(case: Case) -> str:
    """Compares the engine's totals with those that the checker calculates from the records."""
    _need_records(case)
    claim = [ledger.fraction(case.manifest["totals"][name]) for name in package.TOTALS]
    problems = ledger.claim_problems(case.result, claim)
    need(not problems, "; ".join(problems))
    return "calculated again from the records, and the same as the engine's"


def chances(case: Case) -> str:
    """Compares the chance of each record with the run's model.

    The records do not say which model was asked, so this needs one model and one question."""
    _need_records(case)
    if MODELS not in case.files:
        raise NotDone("the run kept no models")
    models = replay.read_models(case.files[MODELS].decode("utf-8"))
    parents = {world.parent for world in case.worlds.values()} - {None}
    if len(models) != 1 or len(parents) != 1:
        raise NotDone("only for a run with one model and one question")
    (name, model), = models.items()
    for world in case.worlds.values():
        if world.parent is not None:
            # The checker's own device works out the chance, and compares it.
            device = replay.Device(replay.Answers([world]), models, 0, replay.Group(1), 0)
            device.reply({"cmd": "DRAW", "model": name})
    return f"every chance is the one of {name!r}, which has {len(model)} entries"


def steps(case: Case) -> str:
    """For an upgrade that is killed: every step has its future, and each note fits its result."""
    _need_records(case)
    if STEPS not in case.files:
        raise NotDone("not a run that is killed at each step")
    known = package.parse(case.files[STEPS], STEPS)
    need(isinstance(known, list) and known and all(isinstance(one, str) for one in known),
         f"{STEPS} is not a list of steps in text")
    ended = {world["world"]: (world["state"], world["note"]) for world in map(json.loads, case.lines())
             if world["state"] in ("passed", "failed")}
    wanted = {"root:0": "not killed: "} | {
        f"root:{number}": f"killed before step {number}, {step}: " for number, step in enumerate(known, 1)}
    for name, (state, note) in ended.items():
        need(name in wanted, f"{name!r} is not one of the {len(known)} steps")
        need(note.startswith(wanted[name]), f"the note of {name!r} names another step")
        need(_all_well(note.removeprefix(wanted[name])) == (state == "passed"),
             f"{name!r} {state}, and its note says otherwise")
    missing = len(wanted) - len(ended)
    if missing:
        raise NotDone(f"{missing} of {len(wanted)} futures have no result")
    return f"each of the {len(known)} steps has a future that is killed there, and one is not killed"


def _all_well(said: str) -> bool:
    """Whether a note says that no customer lost anything. Its counts, if it has any, must say so too."""
    found = ALL_WELL.fullmatch(said)
    return bool(found) and all(got == every for got, every in COUNTS.findall(found["counts"] or ""))


def no_secrets(case: Case) -> str:
    """Looks for keys, addresses and ids in every text. It names the place, never what it found.

    Git's ids look like keys. They have fields of their own, which are left out here."""
    run = {name: value for name, value in case.manifest["run"].items() if name != "link"}
    why = [check["why"] for check in case.manifest["checks"].values()]
    words = [run, sorted(case.manifest["code"] or {}), why, case.manifest.get("limits")]
    texts = {"manifest.json": json.dumps(words, ensure_ascii=False)}
    for name, data in case.files.items():
        for number, line in enumerate(data.decode("utf-8").split("\n"), 1):
            texts[f"{name}, line {number}"] = line
    for place, text in texts.items():
        found = private.found_in(_as_read(text))
        need(not found, f"{place} seems to hold {' and '.join(found)}")
    for number, line in enumerate(case.lines(), 1):
        note = json.loads(line).get("note", "")
        need(len(note) <= MOST_TEXT, f"{RECORDS}, line {number} has a note longer than {MOST_TEXT}")
    return "no key, address, id of a machine or memory was seen"


def _as_read(line: str) -> str:
    """The text of a line of JSON as a reader gets it, so that no \\u hides anything."""
    try:
        return _words(json.loads(line))
    except ValueError:          # one line of a longer file
        return line.replace("\\", " ")


def _words(value: object) -> str:
    """All names and values of a JSON value, one on each line."""
    if isinstance(value, dict):
        return "\n".join(f"{key}\n{_words(one)}" for key, one in value.items())
    if isinstance(value, list):
        return "\n".join(map(_words, value))
    return str(value)


def repeated(case: Case) -> str:
    """Lets the checker run every future with a result again, as a separate process."""
    _need_records(case)
    if not case.program:
        raise NotDone(NOT_REPEATED)
    with tempfile.TemporaryDirectory() as folder:
        for name, data in case.files.items():
            (Path(folder) / name).write_bytes(data)
        models = ["--models", f"{folder}/{MODELS}"] if MODELS in case.files else []
        done = subprocess.run(
            [sys.executable, "-m", "checker", "--json", "--parallel", str(case.parallel), *models,
             f"{folder}/{RECORDS}", "--", *case.program],
            cwd=ROOT, capture_output=True, text=True)
    return _repeat_found(done, sum(world.state in ("passed", "failed") for world in case.worlds.values()))


def _repeat_found(done: subprocess.CompletedProcess[str], wanted: int) -> str:
    """What the checker's answer means. Only a clear answer is taken as one.

    A Python that cannot start also ends with code 1, so the words on stderr are read too."""
    try:
        said = json.loads(done.stdout)
        said = said if isinstance(said, dict) else {}
    except ValueError:
        said = {}
    if done.returncode == 1 and "PROBLEM: " in done.stderr:
        if {one["kind"] for one in said.get("problems", [])} - NO_ANSWER == {VARIES}:
            raise Varies(f"end otherwise from time to time: {', '.join(said['varies'])}")
        raise Unsound(done.stderr.strip()[-500:])
    count = said.get("repeated")
    if done.returncode or type(count) is not int:
        raise NotDone(f"could not be run again: {(done.stderr.strip().splitlines() or ['no answer'])[-1][:300]}")
    if not wanted:
        raise NotDone("no future has a result to compare")
    need(count == wanted, f"only {count} of {wanted} futures were run again")
    return f"{count} futures run again without Virtax, twice each, and the same"


def _need_records(case: Case) -> None:
    """Stops a check that needs the records when these are not sound."""
    if case.result is None:
        raise NotDone("the records are not sound")


STATED = {"records": records, "totals": totals, "chances": chances, "steps": steps,
          "private": no_secrets, "repeated": repeated}
ALL = ("manifest", "files", *STATED)


def one(do, *given) -> dict[str, str]:
    """Runs one check. Whatever goes wrong in it is a failed check, never a passed one."""
    try:
        return {"state": "passed", "why": do(*given)}
    except NotDone as why:
        return {"state": "not done", "why": str(why)}
    except Varies as why:
        return {"state": VARIES, "why": str(why)[:500]}
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError, replay.Mismatch) as error:
        return {"state": "failed", "why": str(error)[:500] or type(error).__name__}


def stated(case: Case) -> dict[str, dict[str, str]]:
    """The checks that a manifest lists."""
    return {name: one(check, case) for name, check in STATED.items()}


@dataclass(frozen=True)
class Report:
    """What a check of a package found."""

    checks: dict[str, dict[str, str]]
    id: str | None = None
    manifest: dict | None = None
    worlds: dict[str, ledger.World] = field(default_factory=dict)
    result: ledger.Totals | None = None
    supported: bool = True

    @property
    def sound(self) -> bool:
        """Whether no check failed. A check that was not done does not count against it."""
        return all(check["state"] != "failed" for check in self.checks.values())

    @property
    def level(self) -> str:
        """The level that we found, whatever the package says about itself."""
        return level.reached(self.checks) if self.supported else level.NOT_SUPPORTED

    @property
    def level_said(self) -> str | None:
        """The level that the maker wrote. None in format 1."""
        return (self.manifest or {}).get("level")


def check(folder: Path, expected: str | None = None, program: list[str] | None = None,
          parallel: int = 1) -> Report:
    """Does every check again. Nothing that the package says about itself is believed.

    `expected` is the id that the package must have. `program` runs every future again."""
    checks = {name: {"state": "not done", "why": "a check before it failed"} for name in ALL}
    manifest, number = None, None
    try:
        manifest, number = package.read_manifest(folder)
        need(expected in (None, number), "this is not the package with the given id")
        checks["manifest"] = {"state": "passed", "why": "in the agreed format" + (
            ", and has the given id" if expected else ". Its id was not compared")}
        files = package.read_files(folder, manifest)
        left_out = f". {package.MACS_OWN} was left out: a Mac makes it" if (folder / package.MACS_OWN).exists() else ""
        checks["files"] = {"state": "passed", "why": f"{len(files)} files, none missing, added or changed{left_out}"}
    except (ValueError, OSError) as error:
        where = "files" if checks["manifest"]["state"] == "passed" else "manifest"
        checks[where] = {"state": "failed", "why": str(error)}
        return Report(checks, number, manifest, supported=not isinstance(error, package.NotSupported))
    case = Case(manifest, files, program or [], parallel)
    checks |= stated(case)
    _compare(manifest, checks)
    return Report(checks, number, manifest, case.worlds, case.result)


def _compare(manifest: dict, checks: dict) -> None:
    """A manifest that states other results than ours is not sound."""
    said = manifest["checks"]
    wrong = [name for name in STATED if name != "repeated"
             and said.get(name, {}).get("state") != checks[name]["state"]]
    if wrong or set(said) != set(STATED):
        checks["manifest"] = {"state": "failed", "why": "it states other checks or results than were found: "
                              + (", ".join(wrong) or "the list is not the agreed one")}
        return
    if manifest["format"] != package.OLD and manifest["level"] != level.claimed(said):
        checks["manifest"] = {"state": "failed", "why": f"it states the level {manifest['level']!r}, "
                              f"and its own checks reach {level.claimed(said)!r}"}
    _hear_maker(said["repeated"], checks["repeated"])


def _hear_maker(said: dict[str, str], ours: dict[str, str]) -> None:
    """Adds what the maker found when it ran the futures again.

    A difference that the maker saw counts for us. A good result is only passed on in words."""
    if said["state"] == "failed" or said["state"] == VARIES and ours["state"] != "failed":
        ours |= {"state": said["state"], "why": "its maker says: " + said["why"]}
    elif ours["state"] == "not done" and said["why"] != ours["why"]:
        ours["why"] = f"not repeated here ({ours['why']}). Its maker says: {said['why']}"
