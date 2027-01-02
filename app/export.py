"""usage: python3 -m app.export FILE.html [--open]

Writes the page and every recorded run into one HTML file. A browser opens it from disk,
without a server, and it loads nothing from any other place. `./run demo` uses this."""

from __future__ import annotations

import base64
import contextlib
import gzip
import json
import sqlite3
import sys
import webbrowser
from pathlib import Path
from urllib.parse import quote

from .programs import PROGRAMS
from .runs import RECORDED, NotAllowed, Runs
from .tested import tests

STATIC = Path(__file__).resolve().parent / "static"
# The modules that app.js imports.
PARTS = ("closing.js", "compare.js", "draw.js", "guide.js", "menu.js", "report.js", "steps.js", "story.js", "terminal.js", "tested.js")


def reports(runs: Runs, name: str) -> dict[str, object]:
    """The reports that the page can open, by path. For an upgrade that is every failed future. For
    another mission it is the one that the page chooses first: all would make the file too large."""
    shown = runs.show(name)
    # The same order as likeliestFailure() in static/app.js.
    failed = sorted((world for world in shown.get("worlds", []) if world["state"] == "failed"), key=lambda world: (bool(world.get("again", {}).get("passed")), "seen" not in world, -world["chance"]))
    found = {}
    for world in failed if shown["about"]["steps"] else failed[:1]:
        with contextlib.suppress(NotAllowed):  # its records do not fit its program: then the page offers none
            found[f"/api/report/{name}/{quote(world['name'], safe='')}"] = runs.report(name, world["name"])
    return found


def answers(runs: Runs) -> dict[str, object]:
    """What the app would answer to each request, by path. Runs are in the order of PROGRAMS."""
    order = list(PROGRAMS)
    names = sorted(runs.names(), key=lambda run: order.index(runs.show(run["name"])["about"]["program"]))
    return {"/api/runs": {"runs": names, "active": None, "can_start": False, "second": None, "programs": {}},
            "/api/tests": tests(),
            **{f"/api/runs/{run['name']}": runs.show(run["name"]) for run in names},
            **{f"/api/compare/{run['name']}": runs.compare(run["name"]) for run in names
               if runs.show(run["name"])["comparable"]},
            **{path: report for run in names for path, report in reports(runs, run["name"]).items()}}


def script(name: str) -> str:
    """A script whose imports have no "/" before the name. The import map of the page finds
    them by that name, because a module inside a page has no address of its own."""
    return (STATIC / name).read_text().replace('from "/', 'from "')


def page(runs: Runs) -> str:
    """The whole file as text. ValueError when index.html lacks a line that is replaced here."""
    # No time in the gzip header, so the same runs give the same file.
    packed = base64.b64encode(gzip.compress(json.dumps(answers(runs)).encode(), mtime=0)).decode()
    parts = {name: "data:text/javascript;base64," + base64.b64encode(script(name).encode()).decode()
             for name in PARTS}
    inside = {
        '<link rel="stylesheet" href="/style.css">': f"<style>\n{(STATIC / 'style.css').read_text()}</style>",
        '<script type="module" src="/app.js"></script>':
            f'<script type="application/json" id="recorded">{packed}</script>\n'
            f'<script type="importmap">{json.dumps({"imports": parts})}</script>\n'
            f'<script type="module">\n{script("app.js")}</script>',
        "{{key}}": ""}
    html = (STATIC / "index.html").read_text()
    for old, new in inside.items():
        if html.count(old) != 1:
            raise ValueError(f"index.html does not have this once: {old}")
        html = html.replace(old, new)
    return html


def main(path: str, *more: str) -> None:
    file = Path(path).resolve()
    try:
        whole = page(Runs(RECORDED, None))
    except (sqlite3.Error, ValueError, KeyError, OSError) as error:
        sys.exit(f"A recorded run is damaged, so no page was made: {error}\n./run verify says which one. Git has it whole: git checkout -- results/app")
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(whole, encoding="utf-8")
    except OSError as error:
        sys.exit(f"The page cannot be written: {error}")
    print(f"Wrote {file} ({file.stat().st_size // 1024} KB). It needs only a browser.")
    if "--open" in more and not webbrowser.open(file.as_uri()):
        print("No browser was found here: open the file yourself.")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or sys.argv[2:] not in ([], ["--open"]):
        sys.exit(__doc__)
    main(*sys.argv[1:])
