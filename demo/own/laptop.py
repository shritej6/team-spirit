"""Runs a program of your own in all its futures, on this computer, without Virtax.

usage: laptop.py FOLDER ARGUMENT [--out FILE] [--futures N]
       laptop.py FOLDER ARGUMENT --future NAME      repeats one future, and shows what it says
       laptop.py --same RECORDS RECORDS             do two runs agree on every future?

FOLDER holds program.sh, which starts the program with ARGUMENT, and models.json, the
chances of what it asks. The program runs as normal processes. This file plays the
quantum device: at each DRAW it goes on with the likeliest answer, and comes back for
the others, likeliest first. It writes the records of docs/INTERFACES.md, section 3, and
then the independent checker runs every future twice more and calculates the totals.

It plays DRAW from error models, and nothing else. Exit code 0: every future passed, or
the two runs agree. 1: a future failed or is unknown, or they do not. 2: it could not
be done, or the checker does not agree."""

from __future__ import annotations

import argparse
import contextlib
import heapq
import itertools
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERDICTS = {"pass": "passed", "fail": "failed"}
MOST_ERRORS = 10  # in one model: each pattern of them is a future


class Refused(Exception):
    """The program cannot be run in this way, or its futures cannot be trusted."""


@dataclass(frozen=True)
class Ending:
    """How one run of the program ended."""

    state: str | None  # passed, failed, or None: it gave no verdict
    note: str


class Program:
    """A folder with a program, as it is started here."""

    def __init__(self, folder: Path, argument: str):
        self.folder = Path(folder).resolve()
        self.command = ["sh", str(self.folder / "program.sh"), argument]
        self.env = {**os.environ, "OWN": str(self.folder), "PYTHONPATH": str(ROOT / "demo/played")}

    def models(self) -> dict[str, list[Fraction]]:
        """The chances of each model. Refused: a table, or a list that is too long to play."""
        models = json.loads((self.folder / "models.json").read_text())
        for name, model in models.items():
            if not isinstance(model, list) or len(model) > MOST_ERRORS:
                raise Refused(f"model {name}: only a list of up to {MOST_ERRORS} chances can be played here")
        return {name: [Fraction(chance) for chance in model] for name, model in models.items()}


def _stop(process: subprocess.Popen) -> None:
    """The program, and everything that it started."""
    # A Mac gives PermissionError when all of them have ended already.
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(process.pid, signal.SIGKILL)


def play(program: Program, answer: Callable[[str], list[int]], seconds: float = 30, show: bool = False) -> Ending:
    """Runs the program once. `answer` gives the errors that happen at each DRAW.
    After `seconds` the program is stopped, and has no verdict."""
    with subprocess.Popen(program.command, env=program.env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=None if show else subprocess.DEVNULL, start_new_session=True) as process:
        late = threading.Timer(seconds, _stop, [process])
        late.start()
        try:
            for line in process.stdout:
                request = _request(line)
                if request["cmd"] == "VERDICT":
                    return Ending(VERDICTS.get(request.get("result")), request.get("note", ""))
                with contextlib.suppress(BrokenPipeError):  # it has ended, and its output says so next
                    process.stdin.write(json.dumps({"errors": answer(request.get("model"))}) + "\n")
                    process.stdin.flush()
            return Ending(None, "")
        finally:
            late.cancel()
            _stop(process)


def _request(line: str) -> dict:
    """One line of the program as a request. Refused if it is anything else."""
    try:
        request = json.loads(line)
    except ValueError:
        request = None
    if not isinstance(request, dict):
        raise Refused(f"the program printed {line[:40]!r}, which is not a request. Other text belongs on stderr")
    if request.get("cmd") not in ("DRAW", "VERDICT"):
        raise Refused(f"the program sent {request.get('cmd')}, and only DRAW and VERDICT can be played here")
    return request


def patterns(chances: list[Fraction]) -> list[tuple[str, Fraction]]:
    """Every answer of an error model with its chance, likeliest first."""
    found = []
    for happens in itertools.product((False, True), repeat=len(chances)):
        p = Fraction(1)
        for chance, one in zip(chances, happens):
            p *= chance if one else 1 - chance
        found.append((",".join(str(at) for at, one in enumerate(happens) if one) or "none", p))
    return sorted((one for one in found if one[1]), key=lambda one: -one[1])


def errors(answer: str) -> list[int]:
    """The numbers in an answer: "0,2" is [0, 2], and "none" is []."""
    return [] if answer == "none" else [int(one) for one in answer.split(",")]


def name(path: list[tuple[str, str]]) -> str:
    """The name of a future, as the engine gives it: "root:" and its answers with points
    between them. `path` has the model and the answer of each question."""
    return ":".join(["root", *[".".join(answer for _, answer in path)] * bool(path)])


class Futures:
    """All futures found so far, and those that wait for their turn."""

    def __init__(self, program: Program):
        self.program, self.models = program, program.models()
        self.records = {"root": {"world": "root", "parent": None, "answer": None, "p": "1", "state": "running", "note": ""}}
        # A heap gives the smallest first, so the chance is negative. `turn` settles equal ones.
        self.waiting, self.turn = [(Fraction(-1), 0, [])], itertools.count(1)

    def run_next(self) -> None:
        """Runs the likeliest future that waits, to its end."""
        less, _, known = heapq.heappop(self.waiting)
        path, weight, asked = list(known), -less, 0
        self.records[name(path)]["state"] = "running"

        def answer(model: str) -> list[int]:
            nonlocal weight, asked
            if asked == len(path):
                text, p = self._split(path, model, weight)
                path.append((model, text))
                weight *= p
            elif path[asked][0] != model:
                raise Refused(f"the program is not the same each time: it asked for {model}, and for {path[asked][0]} before")
            asked += 1
            return errors(path[asked - 1][1])

        ending = play(self.program, answer)
        if asked < len(known):
            raise Refused(f"the program is not the same each time: it asked {asked} questions, and {len(known)} before")
        if ending.state:
            self.records[name(path)] |= {"state": ending.state, "note": ending.note}

    def _split(self, path: list, model: str, weight: Fraction) -> tuple[str, Fraction]:
        """Notes every answer to a new question. Gives the likeliest, and the others wait."""
        if model not in self.models:
            raise Refused(f"there is no model {model} in {self.program.folder / 'models.json'}")
        first, *others = patterns(self.models[model])
        for text, p in (first, *others):
            world = name([*path, (model, text)])
            self.records[world] = {"world": world, "parent": name(path), "answer": text, "p": str(p), "state": "planned", "note": ""}
        self.records[name([*path, (model, first[0])])]["state"] = "running"  # the program goes on with it
        for text, p in others:
            heapq.heappush(self.waiting, (-weight * p, next(self.turn), [*path, (model, text)]))
        return first


def explore(program: Program, most: int) -> dict[str, dict]:
    """The records of up to `most` futures, a parent before its children."""
    futures = Futures(program)
    for _ in range(most):
        if not futures.waiting:
            break
        futures.run_next()
    return futures.records


def one(program: Program, future: str) -> Ending:
    """Repeats one future, and lets the program speak."""
    answers = future.partition(":")[2].split(".") if ":" in future else []
    asked = 0

    def answer(model: str) -> list[int]:
        nonlocal asked
        asked += 1
        if asked > len(answers):
            raise Refused(f"the program asked for more than the {len(answers)} answers of this future")
        return errors(answers[asked - 1])

    ending = play(program, answer, show=True)
    if asked != len(answers):
        raise Refused(f"the program asked {asked} questions, and the future has {len(answers)}")
    return ending


def read(path: Path) -> dict[str, dict]:
    """The records of a file by the name of their world."""
    records = [json.loads(line) for line in Path(path).read_text().splitlines()]
    return {record["world"]: record for record in records}


def same(here: dict[str, dict], there: dict[str, dict]) -> dict[str, object]:
    """Whether two runs have the same futures, with the same chances, verdicts and notes."""
    def told(record: dict | None) -> tuple | None:
        return record and (record["parent"], record["answer"], Fraction(record["p"]), record["state"], record["note"])

    parents = {record["parent"] for record in (*here.values(), *there.values())}
    futures = [world for world in {**here, **there} if world not in parents]
    different = [world for world in {**here, **there} if told(here.get(world)) != told(there.get(world))
                 or world in futures and here[world]["state"] not in VERDICTS.values()]
    return {"same": bool(futures) and not different, "futures": len(futures), "different": [
        {"future": world, **{side: run.get(world) and {key: run[world][key] for key in ("p", "state", "note")}
                             for side, run in (("first", here), ("second", there))}} for world in different]}


def check(program: Program, records: Path) -> dict[str, object]:
    """The independent checker runs each future twice, and calculates the totals."""
    done = subprocess.run([sys.executable, "-m", "checker", "--models", str(program.folder / "models.json"), str(records),
                           "--", *program.command], cwd=ROOT, env=program.env, text=True, capture_output=True)
    if done.returncode:
        raise Refused("the checker does not agree: " + "\n".join(
            line for line in done.stderr.splitlines() if line.startswith(("PROBLEM", "cannot"))) or done.stderr)
    return json.loads(done.stdout)


def run_all(program: Program, out: Path, most: int, words: str) -> int:
    """Runs the futures, has them checked, and prints the totals. Returns the exit code:
    0 only if the chance to pass is exactly 1."""
    records = explore(program, most)
    out.write_text("".join(json.dumps(record) + "\n" for record in records.values()))
    found = check(program, out)
    parents = {record["parent"] for record in records.values()}
    ended = [record for world, record in records.items() if world not in parents]
    failed = [record for record in ended if record["state"] == "failed"]
    count = {state: sum(record["state"] == state for record in ended) for state in ("passed", "running", "planned")}
    print(json.dumps(found, indent=2))
    print(f"{count['passed']} futures passed, {len(failed)} failed, {count['running']} gave no verdict,"
          f" and {count['planned']} were not run.", file=sys.stderr)
    if failed:
        print(f"The first that failed: {failed[0]['note']}\nTo repeat it: python3 demo/own/laptop.py {words}"
              f" --future {failed[0]['world']}", file=sys.stderr)
    return 0 if found["P"] == "1" else 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(usage=__doc__.split("\n\n")[1].removeprefix("usage: "))
    parser.add_argument("words", nargs=2, metavar="FOLDER ARGUMENT")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--futures", type=int, default=1000)
    parser.add_argument("--future")
    parser.add_argument("--same", action="store_true")
    options = parser.parse_args(argv)
    try:
        if options.same:
            found = same(*map(read, options.words))
            print(json.dumps(found, indent=2))
            return 0 if found["same"] else 1
        program = Program(*options.words)
        if options.future:
            ending = one(program, options.future)
            print(json.dumps({"state": ending.state or "unknown", "note": ending.note}))
            return 0 if ending.state == "passed" else 1
        with tempfile.TemporaryDirectory() as folder:
            return run_all(program, options.out or Path(folder) / "records", options.futures, " ".join(options.words))
    except (Refused, OSError, ValueError, KeyError) as error:
        print(f"could not do it: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
