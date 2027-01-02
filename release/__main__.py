"""Decides from an evidence package whether a commit may be released.

Exit code 0: PASS. 1: BLOCK. 2: REVIEW, which is also the answer to any error.
Only 0 may let a release go on.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .answer import EXIT, REVIEW, Decision


def decision(given: argparse.Namespace, program: list[str]) -> Decision:
    """Reads the policy, finds Git's id of each file that it names, and decides. Every error is a REVIEW."""
    policy = commit = None
    try:
        # Imported here and not above: without the checker, Python would end with code 1,
        # which means BLOCK. Here it becomes a REVIEW.
        from evidence.pack import code_ids, git_id

        from .decide import decide, read_policy

        policy = read_policy(given.policy)
        commit = git_id(f"{given.code}^{{commit}}")
        return decide(given.folder, policy, given.id, code_ids(commit, list(policy.code)), commit, program)
    except Exception as error:  # nothing that goes wrong here may look like a PASS or a BLOCK
        return Decision(REVIEW, [f"could not decide: {error or type(error).__name__}"],
                        policy=policy and policy.id, commit=commit)


def main(argv: list[str] | None = None) -> int:
    """Prints the decision as JSON, and in words on stderr. Returns the exit code."""
    words = sys.argv[1:] if argv is None else argv
    cut = words.index("--") if "--" in words else len(words)
    parser = argparse.ArgumentParser(prog="python3 -m release", description=__doc__, epilog=(
        "Add -- PROGRAM ARGS to run every future again without Virtax. Then that must agree too."))
    parser.add_argument("folder", type=Path, help="the evidence package")
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--code", required=True, metavar="COMMIT", help="the commit to be released, such as HEAD")
    parser.add_argument("--id", help="the id of the package, from a place that its maker cannot change")
    made = decision(parser.parse_args(words[:cut]), words[cut + 1:])
    print(json.dumps(made.shown(), indent=1))       # plain ASCII, so that no terminal can refuse it
    print(f"{made.decision}: {'; '.join(made.reasons)}", file=sys.stderr)
    return EXIT[made.decision]


if __name__ == "__main__":
    sys.exit(main())
