#!/usr/bin/env bash
# Do the tests notice when the engine, the checker, the app, a test of demo/ or a script
# is wrong? test-the-tests.json has small wrong changes of the code. Makes each one in a
# copy of its own, and runs the tests that should notice it, JOBS changes at a time (one
# for each processor). Works on a Mac and on Linux, and never changes the files here.
# It fails when a change survives, when one fits the code no more, or when
# those tests fail without any change.
# usage: test-the-tests.sh [WORD...]   only the changes that have such a WORD
set -euo pipefail
cd "$(dirname "$0")/.."
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
python3 - "$WORK" "$@" <<'P'
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WORK, WORDS = Path(sys.argv[1]), sys.argv[2:]
LONGEST = 120  # seconds for the tests of one change
JOBS = int(os.environ.get("JOBS") or os.cpu_count())
NEEDED = ("app", "engine", "evidence", "checker", "demo", "scripts", "shield", "release", "results/app")


def copied(name):
    for folder in NEEDED:
        shutil.copytree(folder, WORK / name / folder, ignore=shutil.ignore_patterns("__pycache__", "build*"))
    return WORK / name


def run(root, tests):
    """Whether the tests pass, and the end of what they said. None: no answer."""
    try:
        done = subprocess.run([sys.executable, "-m", "unittest", *tests], cwd=root, text=True,
                              capture_output=True, timeout=LONGEST)
    except subprocess.TimeoutExpired:
        return None, f"no end after {LONGEST} s"
    # Python can still warn of an open file after its last word.
    said = re.search(r"^(OK|FAILED)\b.*\n(.*ResourceWarning.*\n|\s)*\Z", done.stderr, re.MULTILINE)
    if not said or "_FailedTest" in done.stderr or "Ran 0 tests" in done.stderr:
        return None, done.stderr[-1500:]
    return done.returncode == 0, done.stderr[-1500:]


def no_program(path):
    """Why Python or the shell cannot read the file, if it cannot."""
    if path.suffix == ".sh":
        return subprocess.run(["bash", "-n", path], capture_output=True, text=True).stderr
    try:
        compile(path.read_text(), path, "exec")
    except SyntaxError as error:
        return str(error)
    return None


def tried(number, change):
    """What came of it: caught, or what is wrong."""
    root = copied(f"change-{number}")
    path = root / change["file"]
    text = path.read_text()
    if text.count(change["from"]) != 1:
        return f"DOES NOT FIT: its words are {text.count(change['from'])} times in {change['file']}"
    path.write_text(text.replace(change["from"], change["to"]))
    if error := no_program(path):
        return f"IS NO PROGRAM: {error}"
    passed, said = run(root, change["tests"])
    shutil.rmtree(root, ignore_errors=True)
    if passed is None:
        return f"GAVE NO ANSWER: {said}"
    return "SURVIVED" if passed else "caught"


def main():
    changes = [change for change in json.loads(Path("scripts/test-the-tests.json").read_text())
               if not WORDS or any(word in change["change"] for word in WORDS)]
    if not changes:
        sys.exit("FAIL: no such change")
    began = time.monotonic()
    tests = sorted({test for change in changes for test in change["tests"]})
    # First without any change: a test that fails anyway would seem to notice all.
    plain = copied("unchanged")
    with ThreadPoolExecutor(JOBS) as pool:
        for test, (passed, said) in zip(tests, pool.map(lambda test: run(plain, [test]), tests)):
            if not passed:
                sys.exit(f"FAIL: {test} does not pass without any change\n{said}")
        ends = list(pool.map(tried, range(len(changes)), changes))
    for change, end in zip(changes, ends):
        print(f"{end:8} {change['file']}: {change['change']}")
        print("".join(f"         by {test}\n" for test in change["tests"]), end="")
    wrong = len([end for end in ends if end != "caught"])
    print(f"{'FAIL' if wrong else 'PASS'}: {len(ends) - wrong} of {len(ends)} changes caught"
          f" in {time.monotonic() - began:.0f} s")
    sys.exit(bool(wrong))


main()
P
