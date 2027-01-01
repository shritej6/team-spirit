"""Decides from an evidence package whether a commit may be released.

Exit code 0: PASS. 1: BLOCK. 2: REVIEW, which is also the answer to any error.
Only 0 may let a release go on."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evidence.pack import code_ids

from .decide import EXIT, REVIEW, Decision, decide, read_policy


def decision(given: argparse.Namespace) -> Decision:
    try:
        policy = read_policy(given.policy)
        return decide(given.folder, policy, given.id, code_ids(given.code, list(policy.code)))
    except Exception as error:  # nothing that goes wrong here may look like a PASS or a BLOCK
        return Decision(REVIEW, [f"could not decide: {error or type(error).__name__}"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m release", description=__doc__)
    parser.add_argument("folder", type=Path, help="the evidence package")
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--code", required=True, metavar="COMMIT", help="the commit to be released, such as HEAD")
    parser.add_argument("--id", help="the id of the package, from a place that its maker cannot change")
    made = decision(parser.parse_args(argv))
    print(json.dumps(made.shown(), indent=1, ensure_ascii=False))
    print(f"{made.decision}: {'; '.join(made.reasons)}", file=sys.stderr)
    return EXIT[made.decision]


if __name__ == "__main__":
    sys.exit(main())
