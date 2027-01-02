"""How many wrong changes do the tests notice, when nobody chose the changes?

scripts/test-the-tests.json has changes that somebody thought of. This program draws
them at random, with a seed, from all simple wrong changes in the code that decides:
a comparison turned or off by one, a condition negated, a statement left out, a fixed
value returned, `and` for `or`, a number one higher. Each is made in a copy of the
repository. Then the tests that ran one of its lines run again, the quickest first,
until one fails. A failure counts only when it comes twice.
samples/README.md explains the results that we kept.

usage: sample_changes.py list SEED COUNT             what would be drawn
       sample_changes.py run SEED COUNT OUT [JOBS]   draws, tries, writes OUT (JSON lines)
`git ls-files` names the code, so this needs a clone. It takes an hour or more:
it is no part of the quick checks.
"""
import ast
import json
import os
import queue
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The code that decides, chosen before the first draw. The owner of app/verify.py and
# app/compare.py tests them elsewhere. The rest of demo/ makes states and pictures, and
# gives no verdict.
CODE = ("engine/*.py", "app/*.py", "demo/upgrade/mission.py", "demo/group/group.py", "demo/group/summary.py",
        *(f"demo/power/{name}.py" for name in ("rules", "power", "slept", "summary", "after")),
        *(f"demo/instant/{name}.py" for name in ("instant", "held", "look", "summary")),
        *(f"demo/live/{name}.py" for name in ("rules", "live", "summary")),
        *(f"demo/packages/{name}.py" for name in ("judge", "packages", "together", "points")))
NOT = ("app/verify.py", "app/compare.py")
TESTS = ("engine/tests", "app/tests", "demo/*/tests", "scripts/tests")
TURNED = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE,
          ast.LtE: ast.Gt, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
EDGE = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}
# Python runs this at the start of each process of a test, as `sitecustomize`. It notes the
# first time that each line of our code runs. So we know which tests can notice a change.
TRACER = '''
import os, sys
_root, _to, _tool = os.environ["LINES_OF"] + "/", os.environ["LINES_TO"], sys.monitoring.DEBUGGER_ID
_file, _write = os.open(_to, os.O_WRONLY | os.O_APPEND | os.O_CREAT), os.write    # a test replaces os.write
def _line(code, number):
    if code.co_filename.startswith(_root) and "/tests/" not in code.co_filename:
        _write(_file, f"{code.co_filename[len(_root):]}:{number}\\n".encode())
    return sys.monitoring.DISABLE
sys.monitoring.use_tool_id(_tool, "lines")
sys.monitoring.register_callback(_tool, sys.monitoring.events.LINE, _line)
sys.monitoring.set_events(_tool, sys.monitoring.events.LINE)
'''


# The changes


def _statement(node):
    """Whether this statement can be left out. Those that only print, log or describe a
    command stay: to leave them out is no wrong decision."""
    if isinstance(node, ast.Expr):
        said = ast.unparse(node.value)
        return not isinstance(node.value, ast.Constant) and not said.startswith(("log.", "print(", "command.add_"))
    return isinstance(node, (ast.Assign, ast.AugAssign, ast.Raise, ast.Delete, ast.Continue, ast.Break))


def _expressions(node):
    """Each wrong form of this expression, as (kind of change, new expression)."""
    if isinstance(node, ast.Compare):
        for at, one in enumerate(node.ops):
            for kind, table in (("turned", TURNED), ("off by one", EDGE)):
                if type(one) in table:
                    ops = [*node.ops[:at], table[type(one)](), *node.ops[at + 1:]]
                    yield kind, ast.Compare(node.left, ops, node.comparators)
    elif isinstance(node, ast.BoolOp):
        yield "and/or", ast.BoolOp(ast.Or() if isinstance(node.op, ast.And) else ast.And(), node.values)
    elif isinstance(node, ast.Constant) and type(node.value) in (int, float):
        yield "number", ast.Constant(node.value + 1)


def _changes_at(node):
    """Every change at this node, as (kind, the node that is replaced, its new text)."""
    for kind, new in _expressions(node):
        yield kind, node, f"({ast.unparse(new)})" if not isinstance(new, ast.Constant) else ast.unparse(new)
    if isinstance(node, (ast.If, ast.While, ast.IfExp)) and not isinstance(node.test, ast.Constant):
        yield "negated", node.test, f"(not ({ast.unparse(node.test)}))"
    for test in getattr(node, "ifs", ()):
        yield "negated", test, f"(not ({ast.unparse(test)}))"
    if isinstance(node, ast.Return) and node.value and not (
            isinstance(node.value, ast.Constant) and node.value.value is None):
        was = node.value.value if isinstance(node.value, ast.Constant) else None
        yield "returned", node.value, str(not was) if isinstance(was, bool) else "None"
    if _statement(node):
        yield "left out", node, "pass"


def _skipped(tree):
    """Nodes in which nothing is changed: type hints, the last lines that start a program, and
    the parts of an f-string, whose places older versions of Python give wrongly."""
    for node in ast.walk(tree):
        for name in ("annotation", "returns"):
            if part := getattr(node, name, None):
                yield from ast.walk(part)
        if isinstance(node, ast.JoinedStr):
            yield from (part for part in ast.walk(node) if part is not node)
        if isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'":
            yield from ast.walk(node)


def changes_of(name, text):
    """Every change of one file: where, what it was, and what it becomes."""
    tree, starts = ast.parse(text), [0]
    data = text.encode()
    for line in data.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    skipped = set(map(id, _skipped(tree)))
    for node in ast.walk(tree):
        if id(node) in skipped:
            continue
        for kind, old, new in _changes_at(node):
            start = starts[old.lineno - 1] + old.col_offset
            end = starts[old.end_lineno - 1] + old.end_col_offset
            # `start` and `end` count bytes, as `ast` does, and not letters.
            change = {"file": name, "line": old.lineno, "last": old.end_lineno, "kind": kind,
                      "start": start, "end": end, "from": data[start:end].decode(), "to": new}
            try:
                compile(changed(text, change), name, "exec")
            except SyntaxError:
                continue
            yield change


def changed(text, change):
    """The text of the file after the change."""
    data = text.encode()
    return (data[:change["start"]] + change["to"].encode() + data[change["end"]:]).decode()


def draw(seed, count):
    """The drawn changes, and how many there were to draw from. Sorted first, so that a seed
    always gives the same draw from the same code."""
    files = [name for name in _files(*CODE) if name not in NOT]
    every = [change for name in files for change in changes_of(name, (ROOT / name).read_text())]
    every.sort(key=lambda change: (change["file"], change["start"], change["end"], change["kind"], change["to"]))
    return random.Random(seed).sample(every, count), len(every)


def _files(*patterns):
    """The files that Git knows and that fit a pattern."""
    return subprocess.run(["git", "ls-files", "--", *(f":(glob){one}" for one in patterns)], cwd=ROOT,
                          check=True, capture_output=True, text=True).stdout.split()


# The tests


# Prints the name of each test of one module, in a process of its own.
NAMES = """
import sys, unittest
def names(suite):
    for test in suite:
        yield from names(test) if isinstance(test, unittest.TestSuite) else [test.id()]
print(*names(unittest.defaultTestLoader.loadTestsFromName(sys.argv[1])), sep="\\n")
"""


def tests():
    """The full name of every test."""
    found = []
    for name in _files(*(f"{folder}/test_*.py" for folder in TESTS)):
        module = name.removesuffix(".py").replace("/", ".")
        found += subprocess.run([sys.executable, "-c", NAMES, module], cwd=ROOT, check=True, capture_output=True,
                                text=True, stdin=subprocess.DEVNULL, env=surroundings(ROOT)).stdout.split()
    return found


def surroundings(root, *paths, **more):
    """The environment of a test. The tests in scripts/tests share modules, and find them only
    if this folder is in PYTHONPATH."""
    return os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": ":".join(map(str, (root / "scripts/tests", *paths)))} | more


def copied(folder, name):
    shutil.copytree(ROOT, folder / name, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "build*", "node_modules"))
    return folder / name


def left_running(root):
    """Ends the processes that a stopped test left behind, such as simulated machines. Only
    those with the path of this copy in their command."""
    for line in subprocess.run(["ps", "-Ao", "pid=,command="], capture_output=True, text=True, check=True).stdout.splitlines():
        pid, _, command = line.strip().partition(" ")
        if f"{root}/" in command:
            try:
                os.kill(int(pid), signal.SIGKILL)
            except ProcessLookupError:
                pass        # it ended by itself


def passes(root, test, longest, *paths, **more):
    """Whether the test passes, or None if it did not end in time. And how long it took."""
    began = time.monotonic()
    child = subprocess.Popen([sys.executable, "-m", "unittest", test], cwd=root, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                             env=surroundings(root, *paths, **more))
    try:
        return child.wait(longest) == 0, time.monotonic() - began
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        child.wait()
        return None, time.monotonic() - began


def watched(root, folder, number, test):
    """Runs a test on the unchanged code: its name, whether it passed, its seconds, and the
    lines that it ran."""
    lines = folder / f"lines-{number}"
    good, seconds = passes(root, test, 180, folder / "tracer", LINES_OF=str(root), LINES_TO=str(lines))
    ran = set(lines.read_text().split()) if lines.exists() else set()
    return test, good, seconds, ran


def tried(root, change, known):
    """Makes one change, runs the tests near it, and takes the change back. Returns the change
    with `end` (what came of it; this takes the place of the byte where it ended), `by`
    (the test that noticed it) and `near` (how many tests ran one of its lines)."""
    lines = {f"{change['file']}:{line}" for line in range(change["line"], change["last"] + 1)}
    near = sorted((seconds, test) for test, _, seconds, ran in known if ran & lines)
    path = root / change["file"]
    text = path.read_text()
    path.write_text(changed(text, change))
    end, by = ("missed" if near else "never run"), None
    try:
        for seconds, test in near:
            longest = 30 + 4 * seconds
            good, _ = passes(root, test, longest)
            if not good and not passes(root, test, longest)[0]:
                end, by = ("no end" if good is None else "noticed"), test
                break
    finally:
        path.write_text(text)
        left_running(root)
    return {**change, "end": end, "by": by, "near": len(near)}


def run(seed, count, out, jobs):
    """Draws, tries each change in one of `jobs` copies, and writes one line of JSON for each."""
    chosen, of = draw(seed, count)
    with tempfile.TemporaryDirectory() as made, ThreadPoolExecutor(jobs) as pool:
        folder = Path(made).resolve()
        (folder / "tracer").mkdir()
        (folder / "tracer/sitecustomize.py").write_text(TRACER)
        plain = copied(folder, "plain")
        known = list(pool.map(lambda one: watched(plain, folder, *one), enumerate(tests())))
        bad = [test for test, good, *_ in known if not good]
        print(f"{len(known)} tests, of which these fail without any change: {bad}", flush=True)
        known = [one for one in known if one[1]]
        roots = queue.Queue()
        for number in range(jobs):
            roots.put(copied(folder, f"copy-{number}"))

        def work(change):
            root = roots.get()
            try:
                found = tried(root, change, known)
            finally:
                roots.put(root)
            print(f"{found['end']:9} {found['file']}:{found['line']} {found['kind']}", flush=True)
            return found

        ends = list(pool.map(work, chosen))
    Path(out).write_text("".join(json.dumps({"seed": seed, **end}) + "\n" for end in ends))
    print(f"seed {seed}: {count} of {of} possible changes: {dict(Counter(end['end'] for end in ends))}")


def main(what, seed, count, out=None, jobs="4"):
    if what == "run":
        # A shell ignores Ctrl-C for what runs behind it, and nohup the end of the
        # terminal. A test needs both. With a handler here, a program begun here has neither ignored.
        signal.signal(signal.SIGINT, signal.default_int_handler)
        signal.signal(signal.SIGHUP, lambda *_: None)
        return run(int(seed), int(count), out, int(jobs))
    for change in draw(int(seed), int(count))[0]:
        print(f"{change['file']}:{change['line']} {change['kind']}: {change['from']!r} -> {change['to']!r}")


if __name__ == "__main__":
    main(*sys.argv[1:])
