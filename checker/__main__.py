"""Command line. Exit code 0: agrees. 1: a problem was found. 2: could not check."""
import argparse
import json
import sys
from fractions import Fraction

from . import ledger, replay


def arguments(argv):
    own, command = argv, []
    if "--" in argv:
        cut = argv.index("--")
        own, command = argv[:cut], argv[cut + 1:]
    parser = argparse.ArgumentParser(
        prog="python3 -m checker", usage="%(prog)s [options] EXPORT [-- PROGRAM ...]",
        description="Recalculate a futures-engine result, and repeat its worlds with PROGRAM.")
    parser.add_argument("export", help="one world record on each line")
    parser.add_argument("--claim", nargs=3, type=ledger.fraction, metavar=("F", "P", "U"),
                        help="the totals the engine reported, as exact fractions")
    parser.add_argument("--models", help="JSON file with the error models that DRAW uses")
    parser.add_argument("--only-failed", action="store_true", help="do not repeat passed worlds")
    parser.add_argument("--repeat", type=int, default=2, help="runs of each world (default 2)")
    parser.add_argument("--timeout", type=float, default=30, help="seconds for each run")
    parser.add_argument("--tolerance", type=ledger.fraction, default=Fraction(1, 10**9),
                        help="allowed rounding in p of a measurement (default 1/1000000000)")
    args = parser.parse_args(own)
    if args.repeat < 1 or not 0 < args.timeout < 10**6:
        parser.error("--repeat and --timeout must be more than 0")
    if "--" in argv and not command:
        parser.error("no program after --")
    return args, command


def repeat_worlds(worlds, command, models, args):
    """Return how many worlds were repeated, and the problems."""
    wanted = {"failed"} if args.only_failed else {"failed", "passed"}
    chosen = [w for w in worlds.values() if w.state in wanted]
    problems = []
    for world in chosen:
        problem = replay.world_problem(command, ledger.path(worlds, world.name), world.state,
                                       models, args.tolerance, args.timeout, args.repeat)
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
    args, command = arguments(sys.argv[1:] if argv is None else argv)
    try:
        with open(args.export, encoding="utf-8") as file:
            lines = file.read().removesuffix("\n").split("\n")
        models = {}
        if args.models:
            with open(args.models, encoding="utf-8") as file:
                models = replay.read_models(file.read())
    except (OSError, ValueError) as error:
        print(f"cannot check: {error}", file=sys.stderr)
        return 2
    repeated = 0
    try:
        worlds = ledger.read(lines)
        result = ledger.totals(worlds)
        problems = ledger.claim_problems(result, args.claim) if args.claim else []
        if command:
            repeated, found = repeat_worlds(worlds, command, models, args)
            problems += found
    except ledger.Refused as error:
        problems = error.problems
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
