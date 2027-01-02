"""Runs every future by starting again, so many at once: one JSON line for each. This is
the plain way: each future prepares its own nginx (alone.sh), with no copy.
usage: restarts.py ROOT SPACE STATE HOW COUNT AT_ONCE     as root"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "nginx-start"))
import race  # noqa: E402

race.PATIENCE = 240                       # seconds for one future: many at once prepare slowly


def alone(root, space, state, count):
    """The function that runs one future of this state, as race.run wants it."""
    return lambda how, index: race.call(
        "sh", str(HERE / "alone.sh"), root, space, state, how, str(count), str(index))


def main(root, space, state, how, count, at_once):
    for line in race.run(alone(root, space, state, count), how, range(int(count)), int(at_once)):
        print(json.dumps(line))


if __name__ == "__main__":
    main(*sys.argv[1:])
