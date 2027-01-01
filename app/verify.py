"""usage: python3 -m app.verify

Checks the recorded runs on this computer, without Virtax. The independent
checker, which shares no code with the engine, calculates every total again. Then
it repeats the payment futures: the real shop runs here, and each must end as it
did in its Virtax machine. Last, one result is changed on purpose, and the checker
must object. Exit code 0: all agree."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .cluster import ROOT
from .record import read

PAY = {"pay-before": "before", "pay-usual": "usual", "pay-now": "now"}


def run(*words: object, more_path: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", *map(str, words)], cwd=ROOT, text=True, capture_output=True,
                          env={**os.environ, "PYTHONPATH": more_path} if more_path else None)


def export(recorded: Path, work: Path) -> Path:
    """The records of a run, as the engine writes them for the checker."""
    ledger = Path(shutil.copy(recorded / "run.db", work / f"{recorded.name}.db"))
    done = run("-m", "engine", "export", "--ledger", ledger)
    if done.returncode:
        raise SystemExit(f"cannot read {recorded.name}: {done.stderr.strip()}")
    records = work / f"{recorded.name}.worlds"
    records.write_text(done.stdout)
    return records


def totals(records: Path, recorded: Path) -> str | None:
    """What the checker objects to in the totals that the page shows, if anything."""
    done = run("-m", "checker", records)
    if done.returncode:
        return done.stderr.strip()
    low, high = json.loads(done.stdout)["about"]
    shown = read(recorded / "run.db", {})
    same = abs(low - shown["failed"]) < 1e-12 and abs(high - shown["failed"] - shown["unknown"]) < 1e-12
    return None if same else f"the page shows other numbers than {low} to {high}"


def repeat(records: Path, how: str, work: Path) -> tuple[int, str | None]:
    """Runs the shop again for each future. Gives how many, and what differs."""
    models = work / "models.json"
    models.write_text(run("demo/pay/models.py", "model").stdout)
    done = run("-m", "checker", "--models", models, "--repeat", 1, records, "--",
               sys.executable, "-B", "demo/pay/pay.py", how, work, more_path="demo/played")
    if done.returncode:
        found = [line for line in done.stderr.splitlines() if not line.startswith("order ")]
        return 0, "\n".join(found[:5]) or "the checker stopped"
    return json.loads(done.stdout)["repeated"], None


def change_one(records: Path, work: Path) -> Path:
    """The same records, except that one failed future is said to have passed."""
    lines = records.read_text().splitlines()
    at = next(number for number, line in enumerate(lines) if json.loads(line)["state"] == "failed")
    lines[at] = json.dumps(json.loads(lines[at]) | {"state": "passed"})
    changed = work / "changed.worlds"
    changed.write_text("\n".join(lines) + "\n")
    return changed


def main(folder: Path = ROOT / "results/app") -> int:
    wrong, payments = 0, {}

    def say(good: bool, text: str, why: str | None = None) -> None:
        nonlocal wrong
        wrong += not good
        print(f"{'ok   ' if good else 'WRONG'}  {text}{f': {why}' if why else ''}", flush=True)

    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        print("1. The totals of each recorded run, calculated again")
        for recorded in sorted(path.parent for path in folder.glob("*/about.json")):
            about, records = json.loads((recorded / "about.json").read_text()), export(recorded, work)
            why = totals(records, recorded)
            say(why is None, about["title"], why)
            if about["program"] in PAY:
                payments[about["program"]] = (about["title"], records)
        print("2. The payment futures, run again on this computer without Virtax (about a minute)")
        for program, (title, records) in payments.items():
            count, why = repeat(records, PAY[program], work)
            say(why is None, f"{title}: {count} futures ended as they did in their Virtax machines"
                if why is None else title, why)
        print("3. One failed future changed to passed on purpose")
        if "pay-before" in payments:
            _, why = repeat(change_one(payments["pay-before"][1], work), "before", work)
            say(why is not None, "the checker found it" if why else "the checker did not find it")
    print("Not repeated here: the machines, the driver and the splitting, which need Virtax. Nor the upgrade and the other missions.")
    print("All agree." if not wrong else f"{wrong} did not agree.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
