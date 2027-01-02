"""Futures of instant.py as plain processes, without Virtax: each starts nginx
again, in its own network, files and process numbers (demo/nginx-start).
usage: plain.py race ROOT SPACE HOW AT_ONCE FUTURE...   as root: a line for each
       plain.py given HOW FUTURE                        one of them, in its own space
FUTURE is STEP or STEP,STEP. FUTURExTIMES repeats it.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def futures(words):
    """"30x3" is future "30", three times."""
    found = []
    for word in words:
        future, _, times = word.partition("x")
        found += [future] * int(times or 1)
    return found


def main(what, *words):
    """`race` runs the futures, so many at once. `given` becomes instant.py in one of them."""
    if what == "given":                   # alone.sh starts this file under another name
        program = HERE.parent / "instant" / "instant.py"
        os.execv(sys.executable, [sys.executable, "-B", str(program), "given", *words])
    sys.path.insert(0, str(HERE.parent / "nginx-start"))
    import race
    root, space, how, at_once, *more = words
    for line in race.run(race.plain(root, space), how, futures(more), int(at_once)):
        print(json.dumps({"how": how, "at_once": int(at_once), **line}))


if __name__ == "__main__":
    main(*sys.argv[1:])
