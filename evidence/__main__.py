"""Make or check an evidence package. Exit code 0: no check failed. 1: one did. 2: could not."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checks import check
from .pack import code_ids, pack, read


def options() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python3 -m evidence", description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command")
    make = commands.add_parser("pack", help="make a package from a run")
    make.add_argument("source", type=Path, help="a run folder of the app, or DIRECTORY/NAME of scripts/explore.sh")
    make.add_argument("folder", type=Path, help="the package. It must not exist yet")
    make.add_argument("--where", required=True, help="where it ran, in words")
    make.add_argument("--program", help="what ran, in one word. The app's runs know it")
    make.add_argument("--title", help="what ran, for a reader. The app's runs know it")
    make.add_argument("--link", help="the run's page on GitHub")
    make.add_argument("--commit", help="the commit that was tested")
    make.add_argument("--code", action="append", default=[], metavar="PATH",
                      help="a file or folder of --commit that was tested. Can be given again")
    look = commands.add_parser("check", help="check a package")
    look.add_argument("folder", type=Path)
    look.add_argument("--id", help="the id that the package must have")
    for command in (make, look):
        command.epilog = "Add -- PROGRAM ARGS to run every future again without Virtax (checker/README.md)."
    return parser


def make(given: argparse.Namespace, program: list[str]) -> tuple[str, dict]:
    left = read(given.source)
    about = {name: value for name in ("program", "title") if (value := getattr(given, name))}
    code = code_ids(given.commit, given.code) if given.commit else None
    return pack(left, given.folder, about | {"where": given.where, "link": given.link}, code, program)


def main(argv: list[str] | None = None) -> int:
    words = sys.argv[1:] if argv is None else argv
    cut = words.index("--") if "--" in words else len(words)
    parser = options()
    given, program = parser.parse_args(words[:cut]), words[cut + 1:]
    if given.command == "pack" and bool(given.commit) != bool(given.code):
        parser.error("--commit and --code belong together")
    try:
        if given.command == "pack":
            number, checks = make(given, program)
        else:
            report = check(given.folder, given.id, program)
            number, checks = report.id, report.checks
    except (OSError, ValueError, KeyError) as error:
        print(f"evidence: {error}", file=sys.stderr)
        return 2
    ok = all(one["state"] != "failed" for one in checks.values())
    print(json.dumps({"ok": ok, "id": number, "checks": checks}, indent=1, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
