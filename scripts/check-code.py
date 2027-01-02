"""The limits that this project sets itself, for every file that Git knows:

- a function in Python has up to 40 lines, a file up to 500
- nothing is imported that is not used
- an action of a workflow is named by its commit, with the version beside it
- an image is named by its digest

Prints what breaks them. Exit code 1 when something does. usage: check-code.py [FOLDER]
"""
import ast
import re
import subprocess
import sys
from pathlib import Path

MOST_LINES, MOST_IN_FILE = 40, 500
# A function that is longer, and its length, which may not grow. Take it out once it is shorter.
LONGER = {}  # functions that may be longer, by (path, name)
UNUSED = set()  # imports that are known to be not used: (path, name)
CODE = {".py", ".sh", ".rs", ".c", ".h", ".js", ".mjs", ".css", ".html", ".md"}
# USES finds the action of a step, PINNED a name with a commit, IMAGE a name with its digest.
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)(.*)$", re.MULTILINE)
PINNED = re.compile(r"[\w./-]+@[0-9a-f]{40}")
IMAGE = re.compile(r"docker\.io/[\w./-]+(?::[\w.-]+)?(@sha256:[0-9a-f]{64})?")
FROM = re.compile(r"^FROM\s+(\S+)", re.MULTILINE)


def functions(tree, inside=""):
    """Each function with its full name, such as Class.method, also those inside others."""
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = f"{inside}{node.name}"
            if not isinstance(node, ast.ClassDef):
                yield name, node
            yield from functions(node, f"{name}.")
        else:
            yield from functions(node, inside)


def too_long(path, tree):
    """A line of text for each function with more lines than it may have."""
    for name, node in functions(tree):
        lines, allowed = node.end_lineno - node.lineno + 1, LONGER.get((path, name), MOST_LINES)
        if lines > allowed:
            yield f"{path}:{node.lineno}: {name} has {lines} lines, more than {allowed}"


def words(tree):
    """Every name that the code uses, also in an annotation that is text."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            yield node.id
        for kind in ("annotation", "returns"):
            text = getattr(node, kind, None)
            if isinstance(text, ast.Constant) and isinstance(text.value, str):
                yield from re.findall(r"\w+", text.value)


def unused_imports(path, tree):
    """A line of text for each import whose name the file never uses."""
    if path.endswith("__init__.py"):  # imported for others
        return
    used = set(words(tree))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)) and getattr(node, "module", "") != "__future__":
            for alias in node.names:
                name = alias.asname or alias.name.partition(".")[0]
                if name not in used and (path, name) not in UNUSED:
                    yield f"{path}:{node.lineno}: {name} is imported and not used"


def unpinned_actions(path, text):
    """Actions of GitHub that are named by a tag. A tag can be moved to other code."""
    for found in USES.finditer(text):
        action, more = found.groups()
        if not action.startswith("./") and not (PINNED.fullmatch(action) and re.match(r" # v\d", more)):
            yield f"{path}: {action} is not named by its commit, with its version: owner/name@<40 digits> # v1.2.3"


def unpinned_images(path, text):
    """Images with no digest, and short names in a Dockerfile. IMAGE finds only full names."""
    for found in IMAGE.finditer(text):
        if not found[1]:
            yield f"{path}: the image {found[0]} has no digest (@sha256:...)"
    for name in FROM.findall(text) if Path(path).name == "Dockerfile" else ():
        if not name.startswith("docker.io/"):
            yield f"{path}: name the image {name} in full, docker.io/..., with its digest"


def problems(path, text):
    """What is wrong in one file."""
    kind = Path(path).suffix
    if kind in CODE and text.count("\n") > MOST_IN_FILE:
        yield f"{path} has {text.count(chr(10))} lines, more than {MOST_IN_FILE}"
    if kind == ".py":
        tree = ast.parse(text, path)
        yield from too_long(path, tree)
        yield from unused_imports(path, tree)
    if path.startswith(".github/"):
        yield from unpinned_actions(path, text)
    if kind in (".sh", ".yml", ".yaml") or Path(path).name == "Dockerfile":
        yield from unpinned_images(path, text)


def main():
    """Checks each tracked file of FOLDER, or of this repository. Returns the exit code."""
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=folder, capture_output=True, text=True, check=True).stdout
    found = []
    for path in filter(None, tracked.split("\0")):
        file = folder / path
        if file.suffix in CODE | {".yml", ".yaml"} or file.name == "Dockerfile":
            try:
                found += problems(path, file.read_text(encoding="utf-8"))
            except FileNotFoundError:
                pass  # removed here, and not yet in Git
            except (SyntaxError, UnicodeDecodeError) as error:
                found.append(f"{path} cannot be read: {error}")
    print("\n".join(found), file=sys.stderr, end="\n" if found else "")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
