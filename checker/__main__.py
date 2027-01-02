"""Command line of the checker: python3 -m checker [options] EXPORT [-- PROGRAM ...]

It reads the export of a run, calculates the failure rate again, and compares it with
what the engine said. With PROGRAM it also runs each world again. A world is one copy
of the software, named by the random answers that it received.

Exit code 0: agrees. 1: something disagrees. 2: could not check, or not all of it.
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from fractions import Fraction

from . import ledger, replay, run

# Kinds of problem in which nothing was found to disagree: it could not be checked.
UNCHECKED = {"input", "model", "stopped", "time", "output"}


@dataclass(frozen=True)
class Problem:
    """One thing that is wrong. README.md lists each `kind`."""

    kind: str
    text: str
    world: str | None = None  # None: it is about the whole export

    def __str__(self):
        where = f"{self.world!r}: " if self.world else ""
        return f"cannot check: {self.text}" if self.kind == "input" else f"PROBLEM: {where}{self.text}"


def options():
    parser = argparse.ArgumentParser(
        prog="python3 -m checker", usage="%(prog)s [options] EXPORT [-- PROGRAM ...]",
        description="Recalculate a futures-engine result, and repeat its worlds with PROGRAM.")
    parser.add_argument("export", help="one world record on each line")
    parser.add_argument("--claim", nargs=3, type=ledger.fraction, metavar=("F", "P", "U"),
                        help="the totals the engine reported, as exact fractions")
    parser.add_argument("--json", action="store_true",
                        help="also when something is wrong, print JSON that says what")
    parser.add_argument("--models", help="JSON file with the error models and tables of DRAW")
    parser.add_argument("--records", action="append", default=[], metavar="TABLE=FILE",
                        help="count the recorded shots in FILE, one on each line, and compare "
                             "with a table of --models")
    parser.add_argument("--group", action="store_true",
                        help="repeat a group of machines: PROGRAM -- PROGRAM ..., machine 0 first")
    parser.add_argument("--only-failed", action="store_true", help="do not repeat passed worlds")
    parser.add_argument("--repeat", type=int, default=2, help="runs of each world (default 2)")
    parser.add_argument("--parallel", type=int, default=1, help="worlds to repeat at one time (default 1)")
    parser.add_argument("--timeout", type=float, default=30, help="seconds for each run")
    parser.add_argument("--settle", type=float, default=0.25,
                        help="seconds in which another machine of a group may ask too")
    parser.add_argument("--tolerance", type=ledger.fraction, default=Fraction(1, 10**9),
                        help="allowed rounding in p of a measurement (default 1/1000000000)")
    return parser


def split_commands(words):
    """One command for each machine of a group. They stand between `--`."""
    commands = [[]]
    for word in words:
        if word == "--":
            commands.append([])
        else:
            commands[-1].append(word)
    return commands


def arguments(argv):
    """The options, and one command for each machine. Wrong options end the program with code 2."""
    cut = argv.index("--") if "--" in argv else len(argv)
    command, commands = argv[cut + 1:], []
    parser = options()
    args = parser.parse_args(argv[:cut])
    if min(args.repeat, args.parallel) < 1 or not 0 < args.timeout < 10**6 or not 0 < args.settle < 10**6:
        parser.error("--repeat, --parallel, --timeout and --settle must be more than 0")
    if cut < len(argv):
        commands = split_commands(command) if args.group else [command]
        if not all(commands):
            parser.error("no program after --")
    if args.group and len(commands) < 2:
        parser.error("--group needs two programs or more, with -- between them")
    if not all("=" in given for given in args.records):
        parser.error("--records needs TABLE=FILE")
    return args, commands


def records_problems(args, models):
    """Compares each table of --records with the recorded shots that it was made from."""
    problems = []
    for given in args.records:
        name, _, path = given.partition("=")
        problems.append(replay.table_problem(name, models, read_lines(path)))
    return [Problem("table", problem) for problem in problems if problem]


def read_lines(path):
    """The lines of a file, without the line end that closes the last one."""
    with open(path, encoding="utf-8") as file:
        return file.read().removesuffix("\n").split("\n")


def repeat_worlds(worlds, commands, models, args):
    """Runs each world with a verdict again.

    Returns how many ended as recorded, and the problems of the others."""
    setup = run.Setup(commands, models, args.tolerance, args.timeout,
                      args.repeat, args.settle)
    wanted = {"failed"} if args.only_failed else {"failed", "passed"}
    if not any(w.state in ("failed", "passed") for w in worlds.values()):
        return 0, [Problem("input", "no world has a verdict, so PROGRAM was not run")]
    chosen = [w for w in worlds.values() if w.state in wanted]
    with ThreadPoolExecutor(args.parallel) as pool:
        found = pool.map(lambda world: run.world_problem(
            setup, ledger.path(worlds, world.name), world.state), chosen)
        problems = [Problem(problem.kind, str(problem), world.name)
                    for world, problem in zip(chosen, found) if problem]
    return len(chosen) - len(problems), problems


def report(result, worlds, repeated):
    """Prints the result when nothing is wrong. The failure rate is between F and F + U."""
    low, high = result.failed, result.failed + result.unknown
    print(json.dumps({
        "ok": True, "worlds": len(worlds), "repeated": repeated,
        "F": str(result.failed), "P": str(result.passed), "U": str(result.unknown),
        "U_without_record": str(result.unlisted),
        "failure_rate_between": [str(low), str(high)],
        "about": [float(low), float(high)]}, indent=2))


def refuse(problems, repeated, as_json):
    """Says what is wrong, and gives no failure rate. Returns the exit code.

    A disagreement (1) counts more than something that could not be checked (2)."""
    print("\n".join(map(str, problems)), file=sys.stderr)
    if as_json:
        print(json.dumps({
            "ok": False, "repeated": repeated,
            **{kind: [problem.world for problem in problems if problem.kind == kind]
               for kind in ("differs", "varies")},
            "problems": [asdict(problem) for problem in problems]}, indent=2))
    return 2 if all(problem.kind in UNCHECKED for problem in problems) else 1


def main(argv=None):
    """Checks the tables, the records, the totals and the worlds, in this order. Returns the exit code."""
    sys.set_int_max_str_digits(0)  # exact fractions can be long
    args, commands = arguments(sys.argv[1:] if argv is None else argv)
    try:
        lines = read_lines(args.export)
        models = {}
        if args.models:
            with open(args.models, encoding="utf-8") as file:
                models = replay.read_models(file.read())
        problems = records_problems(args, models)
    except (OSError, ValueError) as error:
        return refuse([Problem("input", str(error))], 0, args.json)
    repeated = 0
    try:
        worlds = ledger.read(lines)
        result = ledger.totals(worlds)
        if args.claim:
            problems += [Problem("totals", text) for text in ledger.claim_problems(result, args.claim)]
        if commands:
            repeated, found = repeat_worlds(worlds, commands, models, args)
            problems += found
    except ledger.Refused as error:
        problems += [Problem("records", text) for text in error.problems]
    except OSError as error:
        problems.append(Problem("input", str(error)))
    if problems:
        return refuse(problems, repeated, args.json)
    report(result, worlds, repeated)
    return 0


if __name__ == "__main__":
    sys.exit(main())
