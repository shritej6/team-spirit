"""Makes or checks an evidence package: the folder with the records of one run.

Exit code 0: no check failed. 1: one failed, or a future varies. 2: could not check, or
could not run the futures again although PROGRAM was given.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import level
from .checks import check
from .pack import code_ids, origin, pack, read
from .package import KINDS


def options() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python3 -m evidence", description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command")
    make = commands.add_parser("pack", help="make a package from a run")
    make.add_argument("source", type=Path, help="a run folder of the app, DIRECTORY/NAME of scripts/explore.sh, or a package")
    make.add_argument("folder", type=Path, help="the package. It must not exist yet")
    make.add_argument("--where", help="where it ran, in words. A package knows it")
    make.add_argument("--program", help="what ran, in one word. The app's runs know it")
    make.add_argument("--title", help="what ran, for a reader. The app's runs know it")
    make.add_argument("--link", help="the run's page on GitHub")
    make.add_argument("--commit", help="the commit that was tested")
    make.add_argument("--code", action="append", default=[], metavar="PATH",
                      help="a file or folder of --commit that was tested. Can be given again. A package knows them")
    _source_options(make)
    look = commands.add_parser("check", help="check a package")
    look.add_argument("folder", type=Path)
    look.add_argument("--id", help="the id that the package must have")
    for command in (make, look):
        command.add_argument("--parallel", type=int, default=1, metavar="N",
                             help="futures to run again at one time, when PROGRAM allows it (default 1)")
        command.epilog = "Add -- PROGRAM ARGS to run every future again without Virtax (checker/README.md)."
    return parser


def _source_options(make: argparse.ArgumentParser) -> None:
    """The options that say where a run comes from, and what it does not show."""
    make.add_argument("--kind", required=True, choices=KINDS,
                      help="real Virtax machines, real machines fed with recorded data, or no real machines")
    make.add_argument("--limit", action="append", required=True, metavar="SENTENCE",
                      help="what the run does not show. Can be given again")
    make.add_argument("--virtax", metavar="VERSION")
    make.add_argument("--cpus", type=int)
    make.add_argument("--memory-gib", type=int)
    make.add_argument("--nested", choices=("yes", "no"), help="whether the server was a virtual machine itself")
    make.add_argument("--at-once", type=int, help="futures at one time. The app's runs know it")


def make(given: argparse.Namespace, program: list[str]) -> tuple[str, dict]:
    """Packs a run as the options say. Returns the id of the package and its checks."""
    left = read(given.source)
    about = {name: value for name in ("program", "title", "where", "link") if (value := getattr(given, name))}
    paths = given.code or list(left.code or {})
    if bool(given.commit) != bool(paths):
        raise ValueError("--commit and --code belong together")
    code = code_ids(given.commit, paths) if given.commit else None
    source = origin(given.kind, given.commit, virtax=given.virtax, cpus=given.cpus, memory_gib=given.memory_gib,
                    nested=given.nested and given.nested == "yes", at_once=given.at_once or left.at_once)
    return pack(left, given.folder, about, code, source, given.limit, program, given.parallel)


def main(argv: list[str] | None = None) -> int:
    """Does one command and prints its result as JSON. Returns the exit code."""
    words = sys.argv[1:] if argv is None else argv
    cut = words.index("--") if "--" in words else len(words)
    parser = options()
    given, program = parser.parse_args(words[:cut]), words[cut + 1:]
    try:
        if given.command == "pack":
            number, checks = make(given, program)
            levels = {"level": level.claimed(checks)}
        else:
            report = check(given.folder, given.id, program, given.parallel)
            number, checks = report.id, report.checks
            levels = {"level": report.level, "level_said": report.level_said}
    except Exception as error:  # whatever goes wrong here is not a finding about the package
        print(f"evidence: {error or type(error).__name__}", file=sys.stderr)
        return 2
    bad = any(one["state"] not in ("passed", "not done") for one in checks.values())
    asked_in_vain = bool(program) and checks["repeated"]["state"] == "not done"
    print(json.dumps({"ok": not (bad or asked_in_vain), "id": number, **levels, "checks": checks},
                     indent=1, ensure_ascii=False))
    return 1 if bad else 2 if asked_in_vain else 0


if __name__ == "__main__":
    sys.exit(main())
