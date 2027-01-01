"""Makes a package from what a run left behind.

A run of the app is a folder with `run.db` and `about.json`. A run of
`scripts/explore.sh` is a set of files NAME.worlds, NAME.json, NAME.checked and,
when kept, NAME.models and NAME.steps. Only what the format names is taken: the
ledger itself and the logs hold ids of machines, and stay where they are.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from . import package
from .checks import ROOT, Case, stated
from .package import MODELS, RECORDS, STEPS, TOTALS, need

# What the engine tells apart and a record does not (INTERFACES.md, section 3).
NO_VERDICT = {"split": "running", "silent": "running"}


@dataclass(frozen=True)
class Left:
    """What a run left behind, in the package's form."""

    files: dict[str, bytes]
    totals: dict[str, str]
    ended_well: bool
    program: str = ""
    title: str = ""


def _optional(**paths: Path) -> dict[str, bytes]:
    return {name: path.read_bytes() for name, path in
            ((MODELS, paths["models"]), (STEPS, paths["steps"])) if path.is_file()}


def from_app(folder: Path) -> Left:
    """A run of the app. Its ledger is only read."""
    ledger = folder / "run.db"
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
                about.get("failed_to_run") is False, about["program"], about["title"])


def from_script(prefix: Path) -> Left:
    """A run of scripts/explore.sh: `prefix` is DIRECTORY/NAME."""
    def beside(ending: str) -> Path:
        return prefix.with_name(f"{prefix.name}.{ending}")
    totals = json.loads(beside("json").read_text(encoding="utf-8"))
    files = {RECORDS: beside("worlds").read_bytes()} | _optional(
        models=beside("models"), steps=beside("steps"))
    # The script lets the checker write this file last. It is empty when that failed.
    checked = beside("checked")
    agreed = checked.is_file() and '"ok": true' in checked.read_text(encoding="utf-8")
    return Left(files, {name: totals[name] for name in TOTALS}, agreed)


def read(source: Path) -> Left:
    return from_app(source) if source.is_dir() else from_script(source)


def code_ids(commit: str, paths: list[str], root: Path = ROOT) -> dict[str, str]:
    """Git's id of each path in a commit."""
    ids = {}
    for path in paths:
        done = subprocess.run(["git", "rev-parse", "--verify", "--end-of-options", f"{commit}:{path}"],
                              cwd=root, capture_output=True, text=True)
        need(done.returncode == 0, f"commit {commit!r} has no {path!r} here")
        ids[path] = done.stdout.strip()
    return ids


def pack(left: Left, folder: Path, about: dict[str, object], code: dict[str, str] | None,
         program: list[str] | None = None) -> tuple[str, dict]:
    """Writes the package, unless it would hold a secret. Returns its id and its checks."""
    run = {"program": left.program, "title": left.title, "ended_well": left.ended_well} | about
    manifest = {"format": package.FORMAT, "run": run, "code": code, "totals": left.totals, "checks": {}}
    checks = stated(Case(manifest, left.files, program or []))
    need(checks["private"]["state"] == "passed", f"nothing was written: {checks['private']['why']}")
    return package.write(folder, manifest | {"checks": checks}, left.files), checks
