"""Makes a package from what a run left behind.

There are three kinds of source:
- a run of the app: a folder with `run.db` and `about.json`
- a run of `scripts/explore.sh`: files NAME.worlds, NAME.json and NAME.checked, and
  NAME.models and NAME.steps when they were kept
- a package: its records are packed anew, with more about where they come from
Only what the format names is taken. The ledger itself and the logs hold ids of machines,
so they stay where they are.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from . import level, package
from .checks import ROOT, STATED, Case, check, one, stated
from .package import MANIFEST, MODELS, RECORDS, STEPS, TOTALS, need

# What the engine tells apart and a record does not (INTERFACES.md, section 3).
NO_VERDICT = {"split": "running", "silent": "running"}


@dataclass(frozen=True)
class Left:
    """What a run left behind, in the package's form."""

    files: dict[str, bytes]
    totals: dict[str, str]
    ended_well: bool
    run: dict[str, object] = field(default_factory=dict)        # what it says about itself
    at_once: int | None = None
    code: dict[str, str] | None = None


def _optional(**paths: Path) -> dict[str, bytes]:
    """The models and the steps, when the run kept them."""
    return {name: path.read_bytes() for name, path in
            ((MODELS, paths["models"]), (STEPS, paths["steps"])) if path.is_file()}


def from_app(folder: Path) -> Left:
    """Reads a run of the app. Its ledger is not changed."""
    ledger = folder / "run.db"
    # SQLite makes files beside a ledger that it reads, unless it is told that nobody changes it.
    # When a -wal file exists, this would hide the newest records, so then it is not told.
    at_rest = not Path(f"{ledger}-wal").exists()
    db = sqlite3.connect(f"{ledger.resolve().as_uri()}?mode=ro{'&immutable=1' if at_rest else ''}", uri=True)
    try:
        rows = db.execute("SELECT name, parent, answer, p, weight, state, note FROM worlds ORDER BY rowid").fetchall()
    finally:
        db.close()
    sums = {state: sum((Fraction(row[4]) for row in rows if row[5] == state), Fraction(0))
            for state in ("failed", "passed")}
    sums["unknown"] = 1 - sum(sums.values())
    lines = [json.dumps({"world": name, "parent": parent, "answer": answer or None, "p": p,
                         "state": NO_VERDICT.get(state, state), "note": note}) + "\n"
             for name, parent, answer, p, _, state, note in rows]
    about = json.loads((folder / "about.json").read_text(encoding="utf-8"))
    files = {RECORDS: "".join(lines).encode()} | _optional(
        models=folder / MODELS, steps=folder / STEPS)
    return Left(files, {name: str(sums[name]) for name in TOTALS},
                about.get("failed_to_run") is False,
                {name: about[name] for name in ("program", "title")}, about.get("parallel"))


def from_script(prefix: Path) -> Left:
    """Reads a run of scripts/explore.sh: `prefix` is DIRECTORY/NAME."""
    def beside(ending: str) -> Path:
        return prefix.with_name(f"{prefix.name}.{ending}")
    totals = json.loads(beside("json").read_text(encoding="utf-8"))
    files = {RECORDS: beside("worlds").read_bytes()} | _optional(
        models=beside("models"), steps=beside("steps"))
    # The script lets the checker write this file last. It is empty when that failed.
    checked = beside("checked")
    agreed = checked.is_file() and '"ok": true' in checked.read_text(encoding="utf-8")
    return Left(files, {name: totals[name] for name in TOTALS}, agreed)


def from_package(folder: Path) -> Left:
    """Reads a sound package of any format. It is not changed, so it keeps its id."""
    report = check(folder)
    need(report.sound, f"{folder} is not a sound package")
    manifest, origin = report.manifest, report.manifest.get("origin", {})
    return Left(package.read_files(folder, manifest), manifest["totals"], manifest["run"]["ended_well"],
                {name: value for name, value in manifest["run"].items() if name != "ended_well"},
                origin.get("at_once"), manifest["code"])


def read(source: Path) -> Left:
    """Reads a source of any of the three kinds."""
    if (source / MANIFEST).exists():
        return from_package(source)
    return from_app(source) if source.is_dir() else from_script(source)


def origin(kind: str, commit: str | None = None, root: Path = ROOT, **noted: object) -> dict[str, object]:
    """Where a run comes from. What was not noted is null, so that nobody takes a guess for a fact."""
    hardware = {name: noted.pop(name, None) for name in package.HARDWARE}
    full = commit and git_id(f"{commit}^{{commit}}", root)
    return {"kind": kind, "commit": full, "engine": full and git_id(f"{full}:engine", root),
            "virtax": None, "at_once": None} | noted | {"hardware": hardware}


def git_id(name: str, root: Path = ROOT) -> str:
    """Git's id of a commit, a file or a folder. Raises Unsound when Git does not know the name."""
    done = subprocess.run(["git", "rev-parse", "--verify", "--end-of-options", name],
                          cwd=root, capture_output=True, text=True)
    need(done.returncode == 0, f"Git does not know {name!r} here")
    return done.stdout.strip()


def code_ids(commit: str, paths: list[str], root: Path = ROOT) -> dict[str, str]:
    """Git's id of each path in a commit."""
    return {path: git_id(f"{commit}:{path}", root) for path in paths}


def pack(left: Left, folder: Path, about: dict[str, object], code: dict[str, str] | None,
         source: dict[str, object] | None = None, limits: list[str] | None = None,
         program: list[str] | None = None, parallel: int = 1) -> tuple[str, dict]:
    """Writes the package, unless it would hold a secret. Returns its id and its checks.

    Without `source` and `limits` it has format 1, which does not say where the run comes from."""
    need(bool(source) == bool(limits), "an origin needs limits, and limits an origin")
    need(left.code in (None, code), "this is not the commit that the source tested")
    run = {"program": "", "title": "", "ended_well": left.ended_well} | left.run | about
    run.setdefault("link", None)
    more = {"origin": source, "limits": limits} if source else {}
    manifest = {"format": package.FORMAT if source else package.OLD, "run": run, **more, "code": code,
                "totals": left.totals, "checks": {}}
    case = Case(manifest, left.files, program or [], parallel)
    manifest["checks"] = checks = stated(case)
    checks["private"] = one(STATED["private"], case)        # now with what the other checks say
    need(checks["private"]["state"] == "passed", f"nothing was written: {checks['private']['why']}")
    if source:
        manifest["level"] = level.claimed(checks)
    return package.write(folder, manifest, left.files), checks
