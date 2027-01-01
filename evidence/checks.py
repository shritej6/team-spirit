"""Every check of a package. Each gives passed, failed or not done, and says why."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from checker import ledger, replay

from . import package, private
from .package import MODELS, RECORDS, STEPS, Unsound, need

ROOT = Path(__file__).resolve().parent.parent
MOST_TEXT = 4096            # the longest text that the device takes
NOT_REPEATED = "give the program to run every future again without Virtax"


class NotDone(Exception):
    """This check cannot be done on this package."""


@dataclass
class Case:
    """What the checks look at. `worlds` and `result` are there once they passed."""

    manifest: dict
    files: dict[str, bytes]
    program: list[str] = field(default_factory=list)
    worlds: dict[str, ledger.World] = field(default_factory=dict)
    result: ledger.Totals | None = None

    def lines(self) -> list[str]:
        return self.files[RECORDS].decode("utf-8").removesuffix("\n").split("\n")


def records(case: Case) -> str:
    worlds = ledger.read(case.lines())
    case.result, case.worlds = ledger.totals(worlds), worlds
    return f"{len(worlds)} records, none double, and every parent is there"


def totals(case: Case) -> str:
    _need_records(case)
    claim = [ledger.fraction(case.manifest["totals"][name]) for name in package.TOTALS]
    problems = ledger.claim_problems(case.result, claim)
    need(not problems, "; ".join(problems))
    return "calculated again from the records, and the same as the engine's"


def chances(case: Case) -> str:
    """The records do not say which model was asked, so this needs one model and one question."""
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
    _need_records(case)
    if STEPS not in case.files:
        raise NotDone("not a run that is killed at each step")
    known = package.parse(case.files[STEPS], STEPS)
    need(isinstance(known, list) and known and all(isinstance(one, str) for one in known),
         f"{STEPS} is not a list of steps in text")
    ended = {world["world"]: world["note"] for world in map(json.loads, case.lines())
             if world["state"] in ("passed", "failed")}
    wanted = {"root:0": "not killed: "} | {
        f"root:{number}": f"killed before step {number}, {step}: " for number, step in enumerate(known, 1)}
    for name, note in ended.items():
        need(name in wanted, f"{name!r} is not one of the {len(known)} steps")
        need(note.startswith(wanted[name]), f"the note of {name!r} names another step")
    missing = len(wanted) - len(ended)
    if missing:
        raise NotDone(f"{missing} of {len(wanted)} futures have no result")
    return f"each of the {len(known)} steps has a future that is killed there, and one is not killed"


def no_secrets(case: Case) -> str:
    """Names the place, never the thing that was found."""
    run = {name: value for name, value in case.manifest["run"].items() if name != "link"}
    why = [check["why"] for check in case.manifest["checks"].values()]
    texts = {"manifest.json": json.dumps([run, sorted(case.manifest["code"] or {}), why], ensure_ascii=False)}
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
    if isinstance(value, dict):
        return "\n".join(f"{key}\n{_words(one)}" for key, one in value.items())
    if isinstance(value, list):
        return "\n".join(map(_words, value))
    return str(value)


def repeated(case: Case) -> str:
    _need_records(case)
    if not case.program:
        raise NotDone(NOT_REPEATED)
    with tempfile.TemporaryDirectory() as folder:
        for name, data in case.files.items():
            (Path(folder) / name).write_bytes(data)
        models = ["--models", f"{folder}/{MODELS}"] if MODELS in case.files else []
        done = subprocess.run(
            [sys.executable, "-m", "checker", *models, f"{folder}/{RECORDS}", "--", *case.program],
            cwd=ROOT, capture_output=True, text=True)
    need(done.returncode == 0, done.stderr.strip()[-500:])
    return f"{json.loads(done.stdout)['repeated']} futures run again without Virtax, twice each, and the same"


def _need_records(case: Case) -> None:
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
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError, replay.Mismatch) as error:
        return {"state": "failed", "why": str(error)[:500] or type(error).__name__}


def stated(case: Case) -> dict[str, dict[str, str]]:
    """The checks that a manifest lists."""
    return {name: one(check, case) for name, check in STATED.items()}


@dataclass(frozen=True)
class Report:
    checks: dict[str, dict[str, str]]
    id: str | None = None
    manifest: dict | None = None
    worlds: dict[str, ledger.World] = field(default_factory=dict)
    result: ledger.Totals | None = None

    @property
    def sound(self) -> bool:
        return all(check["state"] != "failed" for check in self.checks.values())


def check(folder: Path, expected: str | None = None, program: list[str] | None = None) -> Report:
    """Does every check again. Nothing that the package says about itself is believed."""
    checks = {name: {"state": "not done", "why": "a check before it failed"} for name in ALL}
    manifest, number = None, None
    try:
        manifest, number = package.read_manifest(folder)
        need(expected in (None, number), "this is not the package with the given id")
        checks["manifest"] = {"state": "passed", "why": "in the agreed format" + (
            ", and has the given id" if expected else ". Its id was not compared")}
        files = package.read_files(folder, manifest)
        checks["files"] = {"state": "passed", "why": f"{len(files)} files, none missing, added or changed"}
    except (ValueError, OSError) as error:
        where = "files" if checks["manifest"]["state"] == "passed" else "manifest"
        checks[where] = {"state": "failed", "why": str(error)}
        return Report(checks, number, manifest)
    case = Case(manifest, files, program or [])
    checks |= stated(case)
    _compare(manifest["checks"], checks)
    return Report(checks, number, manifest, case.worlds, case.result)


def _compare(said: dict, checks: dict) -> None:
    """A manifest that states another result than ours is not sound."""
    wrong = [name for name in STATED if name != "repeated"
             and said.get(name, {}).get("state") != checks[name]["state"]]
    if wrong or set(said) != set(STATED):
        checks["manifest"] = {"state": "failed", "why": "it states other checks or results than were found: "
                              + (", ".join(wrong) or "the list is not the agreed one")}
    elif said["repeated"]["state"] == "passed" and checks["repeated"]["state"] == "not done":
        checks["repeated"]["why"] = "not repeated here. Its maker says: " + said["repeated"]["why"]
