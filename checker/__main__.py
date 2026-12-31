"""Command line. Exit code 0: agrees. 1: a problem was found. 2: could not check."""
import argparse
import json
import sys
from fractions import Fraction

from . import ledger, replay, run


def options():
    parser = argparse.ArgumentParser(
        prog="python3 -m checker", usage="%(prog)s [options] EXPORT [-- PROGRAM ...]",
        description="Recalculate a futures-engine result, and repeat its worlds with PROGRAM.")
    parser.add_argument("export", help="one world record on each line")
    parser.add_argument("--claim", nargs=3, type=ledger.fraction, metavar=("F", "P", "U"),
                        help="the totals the engine reported, as exact fractions")
    parser.add_argument("--models", help="JSON file with the error models and tables of DRAW")
    parser.add_argument("--records", action="append", default=[], metavar="TABLE=FILE",
                        help="count the recorded shots in FILE, one on each line, and compare "
                             "with a table of --models")
    parser.add_argument("--group", choices=("own", "shared"),
                        help="repeat a group of machines, PROGRAM -- PROGRAM ..., in which each "
                             "has its own quantum register or all share one")
    parser.add_argument("--only-failed", action="store_true", help="do not repeat passed worlds")
    parser.add_argument("--repeat", type=int, default=2, help="runs of each world (default 2)")
    parser.add_argument("--timeout", type=float, default=30, help="seconds for each run")
    parser.add_argument("--settle", type=float, default=0.25,
                        help="seconds in which another machine of a group may ask too")
    parser.add_argument("--tolerance", type=ledger.fraction, default=Fraction(1, 10**9),
                        help="allowed rounding in p of a measurement (default 1/1000000000)")
    return parser


def split_commands(words):
    """The programs of a group stand between `--`."""
    commands = [[]]
    for word in words:
        if word == "--":
            commands.append([])
        else:
            commands[-1].append(word)
    return commands


def arguments(argv):
    """The options, and one command for each machine."""
    cut = argv.index("--") if "--" in argv else len(argv)
    command, commands = argv[cut + 1:], []
    parser = options()
    args = parser.parse_args(argv[:cut])
    if args.repeat < 1 or not 0 < args.timeout < 10**6 or not 0 < args.settle < 10**6:
        parser.error("--repeat, --timeout and --settle must be more than 0")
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
    """Compare each table with the recorded shots it was made from."""
    problems = []
    for given in args.records:
        name, _, path = given.partition("=")
        problems.append(replay.table_problem(name, models, read_lines(path)))
    return [problem for problem in problems if problem]


def read_lines(path):
    with open(path, encoding="utf-8") as file:
        return file.read().removesuffix("\n").split("\n")


def repeat_worlds(worlds, commands, models, args):
    """Return how many worlds were repeated, and the problems."""
    setup = run.Setup(commands, models, args.group == "shared", args.tolerance, args.timeout,
                      args.repeat, args.settle)
    wanted = {"failed"} if args.only_failed else {"failed", "passed"}
    chosen = [w for w in worlds.values() if w.state in wanted]
    problems = []
    for world in chosen:
        problem = run.world_problem(setup, ledger.path(worlds, world.name), world.state)
        if problem:
            problems.append(f"{world.name!r}: {problem}")
    return len(chosen), problems


def report(result, worlds, repeated):
    low, high = result.failed, result.failed + result.unknown
    print(json.dumps({
        "ok": True, "worlds": len(worlds), "repeated": repeated,
        "F": str(result.failed), "P": str(result.passed), "U": str(result.unknown),
        "U_without_record": str(result.unlisted),
        "failure_rate_between": [str(low), str(high)],
        "about": [float(low), float(high)]}, indent=2))


def main(argv=None):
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
        print(f"cannot check: {error}", file=sys.stderr)
        return 2
    repeated = 0
    try:
        worlds = ledger.read(lines)
        result = ledger.totals(worlds)
        if args.claim:
            problems += ledger.claim_problems(result, args.claim)
        if commands:
            repeated, found = repeat_worlds(worlds, commands, models, args)
            problems += found
    except ledger.Refused as error:
        problems += error.problems
    except OSError as error:
        print(f"cannot check: {error}", file=sys.stderr)
        return 2
    if problems:
        print("\n".join(f"PROBLEM: {problem}" for problem in problems), file=sys.stderr)
        return 1
    report(result, worlds, repeated)
    return 0


if __name__ == "__main__":
    sys.exit(main())
