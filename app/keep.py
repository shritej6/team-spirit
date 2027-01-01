"""usage: python3 -m app.keep RESULT PROGRAM FOLDER PARALLEL [MORE]

Keeps a finished run of a test script, so that the app can show it. RESULT is
the path that scripts/explore.sh wrote to, without an ending: RESULT.db and
RESULT.checked. RESULT.began holds when the run began, in seconds since 1970.
PROGRAM is one of app.programs.PROGRAMS, and MORE is said after its question.
Prints the folder that holds the run."""

from __future__ import annotations

import json
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

from .programs import PROGRAMS
from .record import read


def keep(result: Path, program: str, folder: Path, parallel: int, more: str = "") -> Path:
    """Refuses a run that the independent checker did not agree with."""
    checked, ledger = result.with_suffix(".checked"), result.with_suffix(".db")
    if not checked.is_file() or not checked.read_text().strip():
        raise SystemExit(f"refused: the checker did not agree with {result}")
    began, chosen = float(result.with_suffix(".began").read_text()), PROGRAMS[program]
    counts = read(ledger, {})["counts"]
    run = folder / f"{program}-{time.strftime('%m%d-%H%M%S', time.gmtime(began))}"
    run.mkdir(parents=True)
    with closing(sqlite3.connect(ledger)) as old, closing(sqlite3.connect(run / "run.db")) as new:
        old.backup(new)  # whole, also when the ledger still has side files
        new.execute("PRAGMA journal_mode = DELETE")
    about = {"program": program, "title": chosen.title, "question": f"{chosen.question} {more}".strip(),
             "exact": chosen.exact, "worlds": sum(n for state, n in counts.items() if state not in ("split", "planned")),
             "parallel": parallel, "began": began, "ended": checked.stat().st_mtime, "failed_to_run": False}
    (run / "about.json").write_text(json.dumps(about, indent=2) + "\n")
    return run


if __name__ == "__main__":
    if len(sys.argv) not in (5, 6):
        sys.exit(__doc__)
    print(keep(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), int(sys.argv[4]), *sys.argv[5:]))
