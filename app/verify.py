"""usage: python3 -m app.verify [--only MISSION]...

Checks the recorded runs on this computer, without Virtax, in four steps:
1. The independent checker, which shares no code with the engine, calculates every total again.
2. Each file must be the one that was published. Each future of the upgrade must have ended
   as in most of its runs on plain Linux, and each vote as its flipped copies say.
3. The real shop runs here for each payment future, and must end as in the Virtax machine.
4. One result is changed on purpose, and the checker must object to it.

Exit code 0: every run in WANTED is there and agrees. With --only it is those that were
asked for, and the last line says "Partial". 1: something disagreed. 2: something is
missing, invalid or not supported, or could not run. When both happen it is 1."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from . import published
from .cluster import ROOT
from .programs import PROGRAMS
from .record import ENDED, read

# The runs that must be there, and how many futures of each must have a verdict.
# A new recorded run needs a line here, and `python3 -m app.published`.
WANTED = {"upgrade-before": 95, "upgrade-now": 53, "vote": 1000, "nvidia": 1000, "chip": 284,
          "pay-before": 150, "pay-usual": 150, "pay-now": 150}
MODELS, SHOP = "demo/pay/models.py", "demo/pay/pay.py"
SECONDS = 30  # for one future of the shop
PAY = {"pay-before": "before", "pay-usual": "usual", "pay-now": "now"}
NAME = re.compile(r"(.+)-\d{4}-\d{6}")  # MISSION-MMDD-HHMMSS, as the app names a run


class Problem(Exception):
    """Why a check did not end well. `word` is what the output calls it."""
    word = "could not run"


class Missing(Problem):
    word = "missing"


class Invalid(Problem):
    word = "invalid"


class NotSupported(Problem):
    word = "not supported"


class Disagreed(Problem):
    word = "disagreed"


def run(*words: object, more_path: str = "") -> subprocess.CompletedProcess[str]:
    """Runs Python here with these words. `more_path` is a folder of modules for the program."""
    return subprocess.run([sys.executable, "-B", *map(str, words)], cwd=ROOT, text=True, capture_output=True,
                          env={**os.environ, "PYTHONPATH": more_path} if more_path else None)


def last_line(text: str) -> str:
    return (text.strip().splitlines() or ["it said nothing"])[-1]


def ended(recorded: Path, work: Path) -> int:
    """How many futures of a run have a verdict. Also leaves a copy of its ledger in `work`, so
    that nothing here changes the recorded one. Invalid when the ledger is damaged."""
    if not (recorded / "run.db").is_file():
        raise Invalid("it has no run.db")
    ledger = shutil.copy(recorded / "run.db", work / f"{recorded.name}.db")
    try:
        with closing(sqlite3.connect(ledger)) as db:
            state = db.execute("PRAGMA integrity_check").fetchone()[0]
        if state != "ok":
            raise Invalid(f"its run.db is damaged: {last_line(state)}")
        counts = read(recorded / "run.db", {})["counts"]
    except (sqlite3.Error, ValueError) as error:
        raise Invalid(f"its run.db cannot be read: {error}") from error
    return sum(counts.get(state, 0) for state in ENDED)


def must_be_whole(recorded: Path, program: str, work: Path) -> None:
    """Raises Invalid for a run that is damaged, stopped early, or belongs to another mission."""
    try:
        about = json.loads((recorded / "about.json").read_text())
        mission, stopped = about["program"], about["failed_to_run"] is not False
    except FileNotFoundError:
        raise Invalid("it has no about.json") from None
    except (ValueError, KeyError, TypeError) as error:
        raise Invalid(f"its about.json cannot be read: {error!r}") from error
    if mission != program:
        raise Invalid(f"its about.json is of another mission, {mission!r}")
    if stopped:
        raise Invalid("it did not finish, or the checker did not agree with it")
    found = ended(recorded, work)
    if found < WANTED[program]:
        raise Invalid(f"only {found} of {WANTED[program]} futures have a result")
    if PROGRAMS[program].steps:
        try:
            steps = len(json.loads((recorded / "steps.json").read_text()))
        except (OSError, ValueError, TypeError) as error:
            raise Invalid(f"its steps.json cannot be read: {error}") from error
        if found != steps + 1:
            raise Invalid(f"{found} futures have a result, and its steps.json needs {steps + 1}")


def export(recorded: Path, work: Path) -> Path:
    """The file with the records of a run, as the engine writes them for the checker."""
    done = run("-m", "engine", "export", "--ledger", work / f"{recorded.name}.db")
    if done.returncode:
        raise Problem(f"the engine cannot export it: {last_line(done.stderr)}")
    records = work / f"{recorded.name}.worlds"
    records.write_text(done.stdout)
    return records


def totals(records: Path, recorded: Path) -> str | None:
    """What is wrong in the totals that the page shows, or None. Problem when the checker itself
    could not run."""
    done = run("-m", "checker", records)
    if done.returncode == 1 and "PROBLEM: " in done.stderr:
        return done.stderr.strip()
    if done.returncode:
        raise Problem(f"the checker: {last_line(done.stderr)}")
    low, high = json.loads(done.stdout)["about"]
    shown = read(recorded / "run.db", {})
    same = abs(low - shown["failed"]) < 1e-12 and abs(high - shown["failed"] - shown["unknown"]) < 1e-12
    return None if same else f"the page shows other numbers than {low} to {high}"


def check_totals(recorded: Path, program: str, work: Path) -> Path:
    """Step 1 for one run. Gives its records for step 3."""
    must_be_whole(recorded, program, work)
    records = export(recorded, work)
    why = totals(records, recorded)
    if why:
        raise Disagreed(why)
    return records


def check_published(recorded: Path) -> int:
    """Step 2 for one run: how many of its futures were held against runs on plain Linux. A run
    that was rewritten can agree with itself, and not with this."""
    wrong = published.changed(recorded) + published.otherwise(recorded.name, read(recorded / "run.db", {})["worlds"])
    if wrong:
        raise Disagreed("; ".join(wrong[:3]) + (f", and {len(wrong) - 3} more" if len(wrong) > 3 else ""))
    return len(published.again(recorded.name))


def check_beside() -> None:
    """The files outside the runs must be the published ones too."""
    wrong = published.beside_changed()
    if wrong:
        raise Disagreed(f"not the one that was published: {', '.join(wrong)}")


def verdicts(records: Path) -> int:
    """How many of these records have a verdict."""
    return sum(json.loads(line)["state"] in ENDED for line in records.read_text().splitlines())


def run_again(records: Path, how: str, work: Path) -> dict[str, object]:
    """The checker runs the shop again for each future. Gives its answer, good or bad. Problem
    when it gave none."""
    made = run(MODELS, "model")
    if made.returncode:
        raise Problem(f"the chances cannot be made: {last_line(made.stderr)}")
    models = work / "models.json"
    models.write_text(made.stdout)
    done = run("-m", "checker", "--json", "--models", models, "--repeat", 1, "--timeout", SECONDS, records, "--",
               sys.executable, "-B", SHOP, how, work, more_path="demo/played")
    try:
        answer = json.loads(done.stdout)
        if answer["ok"] is not (done.returncode == 0) or done.returncode not in (0, 1, 2):
            raise ValueError("its exit code and its answer do not match")
    except (ValueError, KeyError, TypeError) as error:
        raise Problem(f"the checker gave no answer: {last_line(done.stderr)}") from error
    return answer | {"disagreed": done.returncode == 1}


def objections(answer: dict[str, object]) -> str:
    """The first five problems that the checker named, each with its future."""
    return "\n".join(f"{one['world'] or 'all'}: {one['text']}" for one in answer["problems"][:5])


def repeat(records: Path, how: str, work: Path) -> int:
    """Step 3 for one run: how many futures of the shop ended as recorded. That must be all."""
    answer, wanted = run_again(records, how, work), verdicts(records)
    if not answer["ok"]:
        raise (Disagreed if answer["disagreed"] else Problem)(objections(answer))
    if answer["repeated"] != wanted or not wanted:
        raise Problem(f"the checker repeated {answer['repeated']} of {wanted} futures")
    return wanted


def change_one(records: Path, work: Path) -> Path:
    """The same records, except that one failed future is said to have passed."""
    lines = records.read_text().splitlines()
    at = next((number for number, line in enumerate(lines) if json.loads(line)["state"] == "failed"), None)
    if at is None:
        raise Problem("no future failed, so there is none to change")
    lines[at] = json.dumps(json.loads(lines[at]) | {"state": "passed"})
    changed = work / "changed.worlds"
    changed.write_text("\n".join(lines) + "\n")
    return changed


def control(records: Path, work: Path) -> str:
    """Step 4. A checker that never objects proves nothing. So it must say that the changed
    future ended otherwise than recorded, and that all others agree."""
    changed = change_one(records, work)
    pairs = zip(records.read_text().splitlines(), changed.read_text().splitlines())
    [name] = [json.loads(new)["world"] for old, new in pairs if old != new]
    answer = run_again(changed, "before", work)
    if answer["ok"]:
        raise Disagreed("the checker did not find it")
    if answer["differs"] != [name] or len(answer["problems"]) != 1 or answer["repeated"] != verdicts(changed) - 1:
        raise Problem(f"the checker objects, but not only to the changed future {name}: {objections(answer)}")
    return f"the checker found it, and only it: {name}"


class Report:
    """Prints how each check ended, and counts what did not end well."""

    def __init__(self) -> None:
        self.bad: Counter[str] = Counter()

    def check(self, name: str, action: Callable[[], object], said: Callable[[object], str] | None = None) -> object:
        """Gives what `action` gives, or None when it did not end well. `said` makes the text for
        the line that is printed."""
        try:
            given = action()
        except Problem as problem:
            self.say(problem, name)
        except Exception as error:  # an error that nobody expected is no agreement
            self.say(Problem(f"{type(error).__name__}: {error}"), name)
        else:
            print(f"ok     {said(given) if said else name}", flush=True)
            return given
        return None

    def say(self, problem: Problem, name: str) -> None:
        self.bad[problem.word] += 1
        print(f"{problem.word.upper()}  {name}: {problem}", flush=True)

    def end(self, asked: int) -> int:
        """The last line, and the exit code."""
        if self.bad:
            print("Not verified: " + ", ".join(f"{number} {word}" for word, number in self.bad.items()) + ".")
            return 1 if self.bad[Disagreed.word] else 2
        if asked < len(WANTED):
            print(f"Partial: {asked} of {len(WANTED)} recorded runs were checked, as asked, and they agree.")
        else:
            print(f"All agree. Complete: all {len(WANTED)} recorded runs were checked.")
        return 0


def sort_out(folder: Path, chosen: list[str], report: Report) -> list[tuple[str, Path]]:
    """The mission and folder of each run to check. Says which are missing or unknown."""
    found: dict[str, list[Path]] = {program: [] for program in WANTED}
    for path in sorted(path for path in folder.iterdir() if path.is_dir()) if folder.is_dir() else ():
        named = NAME.fullmatch(path.name)
        if named and named[1] in found:
            found[named[1]].append(path)
        elif len(chosen) == len(WANTED):
            report.say(NotSupported("it is not on the list of runs that are checked here"), path.name)
    for program in chosen:
        if not found[program]:
            report.say(Missing(f"there is no {program}-... in {folder}"), PROGRAMS[program].title)
    return [(program, path) for program in chosen for path in found[program]]


def main(folder: Path = ROOT / "results/app", only: list[str] | None = None) -> int:
    """Runs the four steps, and gives the exit code."""
    chosen = [program for program in WANTED if not only or program in only]
    report, payments, whole = Report(), [], []
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        print("1. The totals of each recorded run, calculated again")
        for program, recorded in sort_out(Path(folder), chosen, report):
            title = PROGRAMS[program].title
            records = report.check(title, lambda: check_totals(recorded, program, work))
            if records:
                whole.append((title, recorded))
            if records and program in PAY:
                payments.append((program, title, records))
        print("2. Each file is the one that was published, and the upgrades ended as on plain Linux")
        for title, recorded in whole:
            report.check(title, lambda: check_published(recorded),
                         lambda count: title + (f": all {count} futures also ended so in most runs without Virtax" if count else ""))
        report.check("The release decisions that the page shows, and the runs on plain Linux", check_beside)
        print("3. The payment futures, run again on this computer without Virtax (about a minute)")
        for program, title, records in payments:
            report.check(title, lambda: repeat(records, PAY[program], work),
                         lambda count: f"{title}: {count} futures ended as they did in their Virtax machines")
        print("4. One failed future changed to passed on purpose")
        before = next((records for program, _, records in payments if program == "pay-before"), None)
        if before:
            report.check("the changed future", lambda: control(before, work), str)
        elif "pay-before" in chosen:
            report.say(Problem("it needs the run above that is not good"), "the changed future")
    left = [program for program in WANTED if program not in chosen]
    if left:
        print(f"Not asked for, so not checked: {', '.join(left)}.")
    print("Not repeated here: the machines, the driver and the splitting, which need Virtax. Nor the upgrade and the other missions.")
    print("The list of checksums is in this repository too. Who changed both is found in its history, not by this.")
    return report.end(len(chosen))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python3 -m app.verify", description="Checks the recorded runs without Virtax.")
    parser.add_argument("--only", action="append", choices=list(WANTED), metavar="MISSION",
                        help=f"check only this run, and say so. Again for more: {', '.join(WANTED)}")
    sys.exit(main(only=parser.parse_args().only))
